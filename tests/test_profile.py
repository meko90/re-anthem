import json
import tempfile
import unittest
from pathlib import Path

from reanthem.db import Database
from reanthem.profile import ProfileError, ProfileService


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        acc = self.db.get_or_create_account("pilot@local")
        self.pid = self.db.get_or_create_persona(acc, "pilot")["id"]
        self.svc = ProfileService(self.db, starter_path="__inesistente__.json")  # usa il default

    def test_starter_created_once(self):
        self.assertTrue(self.svc.ensure_starter(self.pid))
        self.assertFalse(self.svc.ensure_starter(self.pid))
        snap = self.svc.snapshot(self.pid)
        self.assertEqual([j["kind"] for j in snap["javelins"]], ["ranger"])
        self.assertEqual(snap["javelins"][0]["loadout"], {"weapon_1": "weapon.starter_rifle"})
        self.assertEqual(snap["currencies"], {"coin": 0, "embers": 0})

    def test_custom_starter_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text(json.dumps({"javelins": ["storm", "colossus"], "currencies": {"coin": 500}}))
            svc = ProfileService(self.db, starter_path=str(p))
            svc.ensure_starter(self.pid)
            self.assertEqual({j["kind"] for j in svc.javelins(self.pid)}, {"storm", "colossus"})
            self.assertEqual(svc.currencies(self.pid)["coin"], 500)

    def test_equip_rules(self):
        self.svc.ensure_starter(self.pid)
        with self.assertRaises(ProfileError):
            self.svc.equip(self.pid, "ranger", "blast_seal", "weapon.starter_rifle")  # slot dello Storm
        with self.assertRaises(ProfileError):
            self.svc.equip(self.pid, "ranger", "weapon_2", "oggetto.mancante")
        with self.assertRaises(ProfileError):
            self.svc.equip(self.pid, "storm", "weapon_1", "weapon.starter_rifle")  # non sbloccato
        with self.assertRaises(ProfileError):
            self.svc.unlock_javelin(self.pid, "titan")

    def test_inventory_stack_and_unequip_on_remove(self):
        self.svc.ensure_starter(self.pid)
        self.svc.add_item(self.pid, "component.x", 2)
        self.svc.add_item(self.pid, "component.x", 3)
        self.assertEqual({i["item_key"]: i["quantity"] for i in self.svc.inventory(self.pid)}["component.x"], 5)
        self.svc.remove_item(self.pid, "weapon.starter_rifle")
        self.assertEqual(self.svc.javelins(self.pid)[0]["loadout"], {})
        with self.assertRaises(ProfileError):
            self.svc.remove_item(self.pid, "component.x", 99)

    def test_currency_never_negative(self):
        self.svc.ensure_starter(self.pid)
        self.assertEqual(self.svc.grant_currency(self.pid, "coin", 250), 250)
        with self.assertRaises(ProfileError):
            self.svc.grant_currency(self.pid, "coin", -1000)


if __name__ == "__main__":
    unittest.main()
