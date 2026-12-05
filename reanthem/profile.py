"""Profilo del giocatore: Javelin, loadout, inventario, valute, livello pilota.

I dati originali sono andati persi con lo spegnimento dei server EA: qui ogni
nuovo personaggio parte da un profilo iniziale configurabile
(`data/starter_profile.json`).

Le CHIAVI DEGLI OGGETTI sono segnaposto: quelle vere vanno ricavate dai dati
del client (o dalle catture) e mappate in `data/item_catalog.json`. Il modello
e' fatto per non dipendere da quei valori.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .db import Database

JAVELIN_CLASSES = ("ranger", "colossus", "storm", "interceptor")

# Slot del loadout comuni a tutti i Javelin, piu' gli slot specifici per classe.
# Struttura indicativa: va allineata a cio' che il client invia/si aspetta.
COMMON_SLOTS = ("weapon_1", "weapon_2", "component_1", "component_2", "component_3",
                "component_4", "component_5", "component_6")
CLASS_SLOTS = {
    "ranger": ("assault_gear", "support_gear", "ultimate"),
    "colossus": ("heavy_assault_gear", "support_gear", "ultimate"),
    "storm": ("blast_seal", "focus_seal", "support_gear", "ultimate"),
    "interceptor": ("assault_gear", "strike_gear", "support_gear", "ultimate"),
}

DEFAULT_STARTER = {
    "pilot_level": 1,
    "currencies": {"coin": 0, "embers": 0},
    "javelins": ["ranger"],
    "inventory": [
        {"item_key": "weapon.starter_rifle", "quantity": 1,
         "data": {"rarity": "common", "power": 1, "slot_type": "weapon"}},
    ],
    "loadouts": {"ranger": {"weapon_1": "weapon.starter_rifle"}},
}


class ProfileError(ValueError):
    pass


def slots_for(kind: str) -> tuple[str, ...]:
    if kind not in CLASS_SLOTS:
        raise ProfileError(f"classe Javelin sconosciuta: {kind}")
    return COMMON_SLOTS + CLASS_SLOTS[kind]


def load_starter(path: str = "data/starter_profile.json") -> dict:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else DEFAULT_STARTER


@dataclass
class ProfileService:
    db: Database
    starter_path: str = "data/starter_profile.json"

    # -------------------------------------------------------------- creazione
    def ensure_starter(self, persona_id: int) -> bool:
        """Crea il profilo iniziale se il personaggio non ha ancora Javelin.
        Restituisce True se l'ha creato."""
        if self.db.query("SELECT 1 FROM javelins WHERE persona_id=? LIMIT 1", (persona_id,)):
            return False
        s = load_starter(self.starter_path)
        self.db.kv_set(persona_id, "pilot_level", int(s.get("pilot_level", 1)))
        for cur, amount in s.get("currencies", {}).items():
            self.set_currency(persona_id, cur, int(amount))
        for kind in s.get("javelins", []):
            self.unlock_javelin(persona_id, kind)
        for item in s.get("inventory", []):
            self.add_item(persona_id, item["item_key"], item.get("quantity", 1), item.get("data", {}))
        for kind, slots in s.get("loadouts", {}).items():
            for slot, item_key in slots.items():
                self.equip(persona_id, kind, slot, item_key)
        return True

    # ---------------------------------------------------------------- javelin
    def unlock_javelin(self, persona_id: int, kind: str) -> int:
        slots_for(kind)  # valida la classe
        row = self.db.query("SELECT id FROM javelins WHERE persona_id=? AND kind=?", (persona_id, kind))
        if row:
            return row[0]["id"]
        return self.db.execute(
            "INSERT INTO javelins(persona_id, kind, data) VALUES (?, ?, ?)",
            (persona_id, kind, json.dumps({"loadout": {}, "appearance": {}})))

    def javelins(self, persona_id: int) -> list[dict]:
        out = []
        for r in self.db.query("SELECT * FROM javelins WHERE persona_id=? ORDER BY id", (persona_id,)):
            out.append({"id": r["id"], "kind": r["kind"], **json.loads(r["data"])})
        return out

    def _javelin_row(self, persona_id: int, kind: str):
        rows = self.db.query("SELECT * FROM javelins WHERE persona_id=? AND kind=?", (persona_id, kind))
        if not rows:
            raise ProfileError(f"Javelin {kind} non sbloccato")
        return rows[0]

    def equip(self, persona_id: int, kind: str, slot: str, item_key: str | None) -> None:
        if slot not in slots_for(kind):
            raise ProfileError(f"slot {slot!r} non valido per {kind}")
        if item_key is not None and not self.has_item(persona_id, item_key):
            raise ProfileError(f"oggetto {item_key!r} non presente nell'inventario")
        row = self._javelin_row(persona_id, kind)
        data = json.loads(row["data"])
        loadout = data.setdefault("loadout", {})
        if item_key is None:
            loadout.pop(slot, None)
        else:
            loadout[slot] = item_key
        self.db.execute("UPDATE javelins SET data=? WHERE id=?", (json.dumps(data), row["id"]))

    # ------------------------------------------------------------- inventario
    def add_item(self, persona_id: int, item_key: str, quantity: int = 1, data: dict | None = None) -> int:
        if quantity <= 0:
            raise ProfileError("la quantita' deve essere positiva")
        rows = self.db.query("SELECT id, quantity FROM inventory WHERE persona_id=? AND item_key=?",
                             (persona_id, item_key))
        if rows:
            self.db.execute("UPDATE inventory SET quantity=? WHERE id=?",
                            (rows[0]["quantity"] + quantity, rows[0]["id"]))
            return rows[0]["id"]
        return self.db.execute(
            "INSERT INTO inventory(persona_id, item_key, quantity, data) VALUES (?, ?, ?, ?)",
            (persona_id, item_key, quantity, json.dumps(data or {})))

    def remove_item(self, persona_id: int, item_key: str, quantity: int = 1) -> None:
        rows = self.db.query("SELECT id, quantity FROM inventory WHERE persona_id=? AND item_key=?",
                             (persona_id, item_key))
        if not rows or rows[0]["quantity"] < quantity:
            raise ProfileError(f"quantita' insufficiente di {item_key!r}")
        left = rows[0]["quantity"] - quantity
        if left:
            self.db.execute("UPDATE inventory SET quantity=? WHERE id=?", (left, rows[0]["id"]))
        else:
            self.db.execute("DELETE FROM inventory WHERE id=?", (rows[0]["id"],))
            for jav in self.javelins(persona_id):  # sgancia dai loadout
                for slot, key in list(jav.get("loadout", {}).items()):
                    if key == item_key:
                        self.equip(persona_id, jav["kind"], slot, None)

    def has_item(self, persona_id: int, item_key: str) -> bool:
        return bool(self.db.query("SELECT 1 FROM inventory WHERE persona_id=? AND item_key=?",
                                  (persona_id, item_key)))

    def inventory(self, persona_id: int) -> list[dict]:
        return [{"item_key": r["item_key"], "quantity": r["quantity"], **json.loads(r["data"])}
                for r in self.db.query("SELECT * FROM inventory WHERE persona_id=? ORDER BY item_key",
                                       (persona_id,))]

    # ----------------------------------------------------------------- valute
    def set_currency(self, persona_id: int, currency: str, amount: int) -> None:
        if amount < 0:
            raise ProfileError("saldo negativo non ammesso")
        self.db.execute(
            "INSERT INTO currencies(persona_id, currency, amount) VALUES (?, ?, ?) "
            "ON CONFLICT(persona_id, currency) DO UPDATE SET amount=excluded.amount",
            (persona_id, currency, amount))

    def grant_currency(self, persona_id: int, currency: str, delta: int) -> int:
        new = self.currencies(persona_id).get(currency, 0) + delta
        self.set_currency(persona_id, currency, new)
        return new

    def currencies(self, persona_id: int) -> dict[str, int]:
        return {r["currency"]: r["amount"] for r in
                self.db.query("SELECT currency, amount FROM currencies WHERE persona_id=?", (persona_id,))}

    # ---------------------------------------------------------------- export
    def snapshot(self, persona_id: int) -> dict:
        p = self.db.query("SELECT * FROM personas WHERE id=?", (persona_id,))
        if not p:
            raise ProfileError(f"persona {persona_id} inesistente")
        return {
            "persona": {"id": p[0]["id"], "name": p[0]["name"], "account_id": p[0]["account_id"]},
            "pilot_level": self.db.kv_get(persona_id, "pilot_level", 1),
            "currencies": self.currencies(persona_id),
            "javelins": self.javelins(persona_id),
            "inventory": self.inventory(persona_id),
        }
