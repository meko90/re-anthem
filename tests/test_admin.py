import json
import tempfile
import unittest
import urllib.error
import urllib.request

from reanthem import admin
from reanthem.__main__ import Services
from reanthem.blaze.packet import Packet
from reanthem.capture import CaptureLog
from reanthem.config import Config
from reanthem.db import Database
from reanthem.http_server import HttpServer


class AdminTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = Config(capture_dir=self.tmp.name, admin_token="segreto-di-prova")
        self.s = Services(cfg, Database(":memory:"), CaptureLog(self.tmp.name))
        acc = self.s.db.get_or_create_account("pilot@local")
        self.pid = self.s.db.get_or_create_persona(acc, "pilot")["id"]
        self.s.profiles.ensure_starter(self.pid)

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, method, path, body=None):
        status, _, payload = admin.handle(self.s, method, path, json.dumps(body).encode() if body else b"")
        return status, (json.loads(payload) if payload[:1] in b"[{" else payload)

    def test_authorization(self):
        self.assertTrue(admin.authorized(self.s, "127.0.0.1", {}))
        self.assertTrue(admin.authorized(self.s, "::1", {}))
        self.assertFalse(admin.authorized(self.s, "192.168.1.50", {}))
        self.assertFalse(admin.authorized(self.s, "192.168.1.50", {"X-Admin-Token": "sbagliato"}))
        self.assertTrue(admin.authorized(self.s, "192.168.1.50", {"X-Admin-Token": "segreto-di-prova"}))
        self.s.config.admin_token = ""
        self.assertFalse(admin.authorized(self.s, "192.168.1.50", {"X-Admin-Token": ""}))

    def test_page_and_status(self):
        status, page = self.call("GET", "/admin")
        self.assertEqual(status, 200)
        self.assertIn(b"Re-Anthem", page)
        status, st = self.call("GET", "/admin/api/status")
        self.assertIn("ranger", st["javelin_classes"])

    def test_persona_actions(self):
        _, ps = self.call("GET", "/admin/api/personas")
        self.assertEqual(ps[0]["name"], "pilot")
        status, r = self.call("POST", f"/admin/api/personas/{self.pid}/currency", {"currency": "coin", "delta": 100})
        self.assertEqual((status, r["amount"]), (200, 100))
        self.call("POST", f"/admin/api/personas/{self.pid}/javelins", {"kind": "storm"})
        self.call("POST", f"/admin/api/personas/{self.pid}/items", {"item_key": "weapon.x"})
        status, snap = self.call("POST", f"/admin/api/personas/{self.pid}/equip",
                                 {"kind": "storm", "slot": "weapon_1", "item_key": "weapon.x"})
        self.assertEqual(status, 200)
        storm = next(j for j in snap["javelins"] if j["kind"] == "storm")
        self.assertEqual(storm["loadout"], {"weapon_1": "weapon.x"})

    def test_errors_are_400(self):
        status, r = self.call("POST", f"/admin/api/personas/{self.pid}/javelins", {"kind": "titan"})
        self.assertEqual(status, 400)
        status, _ = self.call("POST", f"/admin/api/personas/{self.pid}/currency", {"currency": "coin"})
        self.assertEqual(status, 400)
        status, _ = self.call("GET", "/admin/api/personas/9999")
        self.assertEqual(status, 400)

    def test_capture_summary_and_path_safety(self):
        self.s.capture.packet("in", "x", Packet(0x0009, 0x0002))      # gestito (ping)
        self.s.capture.packet("in", "x", Packet(0x0004, 0x0077))      # non gestito
        self.s.capture.http({"method": "GET", "path": "/foo?a=1", "matched": False})
        _, caps = self.call("GET", "/admin/api/captures")
        name = caps[0]["name"]
        _, summary = self.call("GET", f"/admin/api/captures/{name}/summary")
        self.assertEqual([u["cmd"] for u in summary["unhandled"]], ["GAME_MANAGER.0x0077"])
        self.assertEqual(summary["http"], [["GET /foo  [non gestito]", 1]])
        status, _ = self.call("GET", "/admin/api/captures/..%5C..%5Cconfig.json/summary")
        self.assertEqual(status, 400)

    def test_mods_activation_live(self):
        from pathlib import Path
        from unittest import mock
        mods_dir = Path(self.tmp.name) / "mods"
        for name in ("a", "b"):
            (mods_dir / name).mkdir(parents=True)
            (mods_dir / name / "mod.json").write_text(json.dumps({"name": name.upper(), "version": "1.0.0"}))
        cfg_file = Path(self.tmp.name) / "config.json"
        self.s.config_path = str(cfg_file)
        with mock.patch("reanthem.mods.MODS_DIR", mods_dir):
            status, ms = self.call("POST", "/admin/api/mods", {"active": ["b", "a"]})
            self.assertEqual(status, 200)
            self.assertEqual(self.s.config.mods, ["b", "a"])                    # effetto immediato
            self.assertEqual(json.loads(cfg_file.read_text())["mods"], ["b", "a"])  # salvato
            self.assertEqual({m["folder"]: m["order"] for m in ms}, {"a": 1, "b": 0})
            status, _ = self.call("POST", "/admin/api/mods", {"active": ["inesistente"]})
            self.assertEqual(status, 400)
            status, _ = self.call("POST", "/admin/api/mods", {"active": ["a", "a"]})
            self.assertEqual(status, 400)

    def test_http_server_serves_admin_on_localhost(self):
        srv = HttpServer(self.s, "127.0.0.1", 0)
        port = srv.httpd.server_address[1]
        srv.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/admin/api/personas") as r:
                self.assertEqual(json.loads(r.read())[0]["name"], "pilot")
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
