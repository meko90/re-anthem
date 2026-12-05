import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


def load_patch():
    path = Path(__file__).resolve().parent.parent / "tools" / "patch.py"
    spec = importlib.util.spec_from_file_location("patch_tool", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["patch_tool"] = mod
    spec.loader.exec_module(mod)
    return mod


patch = load_patch()


class PatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.mods, self.dist, self.cfg = base / "mods", base / "dist", base / "config.json"
        d = patch.cmd_new("bilanciamento", "Bilanciamento 1", "1.0.0", mods_dir=self.mods)
        (d / "gameconfig" / "tuning.json").write_text(json.dumps({"damage": {"rifle": 12}}))

    def tearDown(self):
        self.tmp.cleanup()

    def build(self):
        return patch.build("bilanciamento", mods_dir=self.mods, dist=self.dist)

    def test_build_verify_install_roundtrip(self):
        z = self.build()
        self.assertEqual(z.name, "bilanciamento-1.0.0.zip")
        m = patch.verify(z)
        self.assertEqual(set(m["files"]), {"mod.json", "gameconfig/tuning.json"})

        target = Path(self.tmp.name) / "server_mods"
        dest = patch.install(z, activate=True, mods_dir=target, config_path=self.cfg)
        self.assertEqual(json.loads((dest / "gameconfig/tuning.json").read_text()), {"damage": {"rifle": 12}})
        self.assertEqual(json.loads(self.cfg.read_text())["mods"], ["bilanciamento"])
        # reinstallare (aggiornamento) non duplica l'attivazione
        patch.install(z, activate=True, mods_dir=target, config_path=self.cfg)
        self.assertEqual(json.loads(self.cfg.read_text())["mods"], ["bilanciamento"])

    def test_rejects_non_json_files(self):
        (self.mods / "bilanciamento" / "virus.exe").write_bytes(b"MZ")
        with self.assertRaises(patch.PatchError):
            self.build()

    def test_rejects_invalid_json_and_bad_version(self):
        (self.mods / "bilanciamento" / "gameconfig" / "rotto.json").write_text("{non json")
        with self.assertRaises(patch.PatchError):
            self.build()
        (self.mods / "bilanciamento" / "gameconfig" / "rotto.json").unlink()
        (self.mods / "bilanciamento" / "mod.json").write_text(json.dumps({"name": "x", "version": "v1"}))
        with self.assertRaises(patch.PatchError):
            self.build()

    def _tamper(self, z: Path, extra: dict | None = None, replace: dict | None = None) -> Path:
        out = z.with_name("manomessa.zip")
        with zipfile.ZipFile(z) as src, zipfile.ZipFile(out, "w") as dst:
            for n in src.namelist():
                data = (replace or {}).get(n, src.read(n))
                dst.writestr(n, data)
            for n, data in (extra or {}).items():
                dst.writestr(n, data)
        return out

    def test_detects_tampering(self):
        z = self.build()
        modified = self._tamper(z, replace={"bilanciamento/gameconfig/tuning.json": b'{"damage": 9999}'})
        with self.assertRaisesRegex(patch.PatchError, "checksum"):
            patch.verify(modified)
        smuggled = self._tamper(z, extra={"../../evil.json": b"{}"})
        with self.assertRaisesRegex(patch.PatchError, "non dichiarati"):
            patch.verify(smuggled)

    def test_folder_name_rules(self):
        with self.assertRaises(patch.PatchError):
            patch.cmd_new("Nome Con Spazi", "x", "1.0.0", mods_dir=self.mods)
        with self.assertRaises(patch.PatchError):
            patch.cmd_new("bilanciamento", "x", "1.0.0", mods_dir=self.mods)   # esiste gia'


if __name__ == "__main__":
    unittest.main()
