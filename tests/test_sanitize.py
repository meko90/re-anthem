import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


def load():
    path = Path(__file__).resolve().parent.parent / "tools" / "sanitize_capture.py"
    spec = importlib.util.spec_from_file_location("sanitize_capture", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["sanitize_capture"] = mod
    spec.loader.exec_module(mod)
    return mod


san = load()

SECRETS = ["eyJsecret-token", "mario.rossi@example.com", "93.44.12.7", "SuperPilota", "abc123cookie"]


class SanitizeTests(unittest.TestCase):
    def run_on(self, records, keep_hex=False):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "in.jsonl", Path(d) / "out.jsonl"
            src.write_text("\n".join(json.dumps(r) for r in records) + "\n{rotto\n", encoding="utf-8")
            n = san.sanitize_file(src, dst, keep_hex)
            return n, dst.read_text(encoding="utf-8")

    def test_no_secret_survives(self):
        records = [
            {"kind": "blaze", "dir": "in", "peer": "93.44.12.7:5000", "cmd": "AUTHENTICATION.login",
             "component": 1, "command": 10, "payload_hex": "deadbeef",
             "decoded": {"AUTH": "eyJsecret-token", "MAIL": "mario.rossi@example.com",
                         "SESS": {"DSNM": "SuperPilota", "PID": 7}}},
            {"kind": "http", "method": "GET", "path": "/api/character/7/characters",
             "host": "93.44.12.7:8080",
             "headers": {"Authorization": "Bearer eyJsecret-token", "Cookie": "abc123cookie", "Accept": "*/*"},
             "body": json.dumps({"access_token": "eyJsecret-token", "level": 30, "lancerName": "SuperPilota"})},
            {"kind": "raw", "dir": "in", "peer": "93.44.12.7:5000", "hex": "6579 4a73"},
        ]
        n, out = self.run_on(records)
        self.assertEqual(n, 3)                       # riga corrotta scartata
        for s in SECRETS:
            self.assertNotIn(s, out, s)
        self.assertIn('"PID": 7', out)               # dati utili conservati
        http_body = json.loads(json.loads(out.splitlines()[1])["body"])
        self.assertEqual(http_body["level"], 30)
        self.assertIn('"Accept": "*/*"', out)

    def test_placeholders_are_stable(self):
        rec = {"kind": "blaze", "decoded": {"AUTH": "tok-1"}}
        _, out = self.run_on([rec, rec])
        a, b = [json.loads(line)["decoded"]["AUTH"] for line in out.splitlines()]
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("<auth-"))

    def test_keep_hex_only_without_sensitive_fields(self):
        clean = {"kind": "blaze", "payload_hex": "0102", "decoded": {"TIME": 1}}
        dirty = {"kind": "blaze", "payload_hex": "0304", "decoded": {"AUTH": "x"}}
        _, out = self.run_on([clean, dirty], keep_hex=True)
        first, second = [json.loads(line) for line in out.splitlines()]
        self.assertEqual(first["payload_hex"], "0102")
        self.assertEqual(second["payload_hex"], "<rimosso>")


if __name__ == "__main__":
    unittest.main()
