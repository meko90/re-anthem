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

    def test_token_roundtrip(self):
        status, tok = self.req("POST", "/connect/token")
        self.assertEqual((status, tok["expires_in"]), (200, 86400))
        claims = bigs.verify_token(tok["access_token"], bigs._secret())
        self.assertEqual(claims["sub"], str(self.pid))
        self.assertIsNone(bigs.verify_token(tok["access_token"][:-2] + "xx", bigs._secret()))
        # stesse route anche sotto /nucleus e /auth
        self.assertEqual(self.req("POST", "/nucleus/token")[0], 200)
        self.assertEqual(self.req("POST", "/auth/")[0], 200)

    def test_characters(self):
        status, chars = self.req("GET", f"/api/character/{self.pid}/characters")
        self.assertEqual((status, chars[0]["lancerName"], chars[0]["level"]), (200, "Pilota", 1))
        self.req("PUT", f"/api/character/{self.pid}/characters/{self.pid}/name", {"name": "Nuovo"})
        _, ch = self.req("GET", f"/api/character/{self.pid}/characters/active")
        self.assertEqual(ch["name"], "Nuovo")
        self.assertEqual(self.req("GET", "/api/character/999/characters")[0], 404)

    def test_persistence(self):
        status, r = self.req("PUT", f"/api/character/{self.pid}/persistence", {"blob": [1, 2, 3]})
        self.assertEqual(status, 200)
        self.assertIn("transactionId", r)
        self.assertEqual(self.req("GET", f"/api/character/{self.pid}/persistence")[1], {"blob": [1, 2, 3]})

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
