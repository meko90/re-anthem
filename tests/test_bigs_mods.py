import json
import os
import tempfile
import unittest
from pathlib import Path

from reanthem import bigs, mods
from reanthem.__main__ import Services
from reanthem.capture import CaptureLog
from reanthem.config import Config
from reanthem.db import Database
from reanthem.web import HttpRequest


def write(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


class ModTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.mods = self.data / "mods"

    def tearDown(self):
        self.tmp.cleanup()

    def test_layering_order_and_deep_merge(self):
        write(self.data / "gameconfig/tuning.json", {"damage": {"rifle": 10, "pistol": 5}, "tags": ["a"]})
        write(self.mods / "bilanciamento/gameconfig/tuning.json", {"damage": {"rifle": 20}})
        write(self.mods / "hardcore/gameconfig/tuning.json", {"damage": {"rifle": 30}, "tags": ["b"]})
        cfg = Config(mods=["bilanciamento", "hardcore"])
        out = mods.load_layered(cfg, "gameconfig/tuning.json", data_dir=self.data, mods_dir=self.mods)
        self.assertEqual(out, {"damage": {"rifle": 30, "pistol": 5}, "tags": ["b"]})
        cfg.mods = ["hardcore", "bilanciamento"]   # l'ordine conta
        out = mods.load_layered(cfg, "gameconfig/tuning.json", data_dir=self.data, mods_dir=self.mods)
        self.assertEqual(out["damage"]["rifle"], 20)

    def test_inactive_mods_ignored_and_listing(self):
        write(self.mods / "spento/gameconfig/tuning.json", {"x": 1})
        write(self.mods / "spento/mod.json", {"name": "Mod spento", "version": "1.2.0"})
        cfg = Config(mods=[])
        self.assertEqual(mods.load_layered(cfg, "gameconfig/tuning.json", data_dir=self.data,
                                           mods_dir=self.mods), {})
        (m,) = mods.list_mods(cfg, mods_dir=self.mods)
        self.assertEqual((m["name"], m["version"], m["active"]), ("Mod spento", "1.2.0", False))

    def test_path_traversal_rejected(self):
        with self.assertRaises(ValueError):
            mods.load_layered(Config(), "../config.json", data_dir=self.data)


class BigsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)            # data/ e segreto in una cartella temporanea
        self.s = Services(Config(), Database(":memory:"), CaptureLog("captures"))
        acc = self.s.db.get_or_create_account("x")
        self.pid = self.s.db.get_or_create_persona(acc, "Pilota")["id"]
        self.s.profiles.ensure_starter(self.pid)
        self.s.last_login_by_ip["127.0.0.1"] = self.pid

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        r = bigs.handle(self.s, HttpRequest(method, path, "", headers or {},
                                            json.dumps(body).encode() if body is not None else b"",
                                            "127.0.0.1"))
        return None if r is None else (r[0], json.loads(r[2]))

    def raw(self, method, path, body=b""):
        return bigs.handle(self.s, HttpRequest(method, path, "", {}, body, "127.0.0.1"))

    def test_connect_token_exact_spacing(self):
        # il client cerca i motivi testuali con gli spazi attorno ai due punti
        status, _, body = self.raw("POST", "/connect/token", b"grant_type=client_credentials")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertIn('"access_token" : "', text)
        self.assertIn('"expires_in" : 86400', text)
        claims = bigs.verify_token(json.loads(text)["access_token"], bigs._secret())
        self.assertEqual((claims["sub"], claims["psid"], claims["usage"]), (str(self.pid), self.pid, "server"))

    def test_token_endpoints(self):
        _, tok = self.req("POST", "/token")
        self.assertEqual(set(tok), {"access_token", "token_type", "expires_in", "refresh_token", "id_token"})
        self.assertIsNone(bigs.verify_token(tok["access_token"][:-2] + "xx", bigs._secret()))
        _, ex = self.req("POST", "/auth/", {"tokenType": "x", "clientId": "y"})   # scambio, sotto /auth
        self.assertEqual((ex["expires"], ex["expiresInSec"]), (86400, 86400))
        self.assertTrue(bigs.verify_token(ex["token"], bigs._secret()))
        self.assertEqual(self.req("POST", "/nucleus/token")[0], 200)
        self.assertEqual(self.req("GET", "/")[1], {})

    def test_characters_format(self):
        base = f"/api/character/{self.pid}/characters"
        _, lst = self.req("GET", base)
        (entry,) = lst["characters"]
        self.assertEqual(entry["characterId"], "1")
        self.assertEqual(set(entry["character"]), {"skills", "name", "gender", "xp", "level",
                                                   "playTime", "appearanceData", "lancerName"})
        self.assertEqual(entry["character"]["lancerName"], "Pilota")

        self.assertEqual(self.req("PUT", f"{base}/1/name", {"name": "Nuovo"})[1], {})
        self.req("PUT", f"{base}/1/gender", {"gender": "Female"})
        self.req("POST", f"{base}/1/appearance", {"appearanceData": "abc"})
        _, active = self.req("GET", f"{base}/active")
        self.assertEqual((active["characterId"], active["character"]["name"], active["character"]["gender"],
                          active["character"]["appearanceData"]), ("1", "Nuovo", "Female", "abc"))
        _, one = self.req("GET", f"{base}/1")
        self.assertEqual(one["character"]["name"], "Nuovo")
        self.assertEqual(self.req("GET", f"{base}/99")[1], {})

    def test_create_pilot(self):
        base = f"/api/character/{self.pid}/characters"
        status, created = self.req("POST", base, {"character": {"name": "Seconda", "gender": "Male"}})
        self.assertEqual((status, created["characterId"], created["character"]["gender"]), (200, "2", "Male"))
        self.assertEqual(len(self.req("GET", base)[1]["characters"]), 2)
        self.assertEqual(self.req("POST", base, {"name": "x" * 65})[0], 400)
        self.assertEqual(self.req("POST", base, {"gender": "Altro"})[1]["character"]["gender"], "")

    def test_level_from_optional_thresholds(self):
        self.s.db.kv_set(self.pid, "xp:1", 3500)
        base = f"/api/character/{self.pid}/characters/active"
        self.assertEqual(self.req("GET", base)[1]["character"]["level"], 1)   # nessuna tabella: livello salvato
        write(Path("data/gameconfig/pilot_levels.json"), [1000, 3000, 6000])
        self.assertEqual(self.req("GET", base)[1]["character"]["level"], 3)

    def test_persistence_merge(self):
        path = "/api/character/1/persistence"
        _, empty = self.req("GET", path)
        self.assertEqual(json.loads(empty["persistenceJsonData"]), [])
        first = [{"DefinitionId": 10, "RegisteredDefPropArray": [1]}, {"DefinitionId": 20, "RegisteredDefPropArray": []}]
        status, r = self.req("PUT", path, {"transactionId": "t-1", "persistenceJsonProp": json.dumps(first)})
        self.assertEqual((status, r["transactionId"]), (200, "t-1"))
        self.req("PUT", path, {"transactionId": "t-2",
                               "persistenceJsonProp": json.dumps([{"DefinitionId": 10, "RegisteredDefPropArray": [2]}])})
        data = json.loads(self.req("GET", path)[1]["persistenceJsonData"])
        self.assertEqual(data, [{"DefinitionId": 10, "RegisteredDefPropArray": [2]},
                                {"DefinitionId": 20, "RegisteredDefPropArray": []}])

    def test_gameconfig_uses_mods(self):
        write(Path("data/gameconfig/loottables.json"), {"drop_rate": 1.0})
        write(Path("data/mods/doppio-loot/gameconfig/loottables.json"), {"drop_rate": 2.0})
        self.assertEqual(self.req("GET", "/api/gameconfig/loottables")[1], {"drop_rate": 1.0})
        self.s.config.mods = ["doppio-loot"]
        self.assertEqual(self.req("GET", "/api/gameconfig/loottables")[1], {"drop_rate": 2.0})
        self.assertEqual(self.req("GET", "/api/gameconfig/weather/fortTarsis")[1], {})

    def test_unknown_falls_through(self):
        self.assertIsNone(self.req("GET", "/api/guilds/123"))
        self.assertIsNone(self.req("GET", "/api/gameconfig/inventato"))


if __name__ == "__main__":
    unittest.main()
