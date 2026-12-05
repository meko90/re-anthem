"""Persistenza locale (SQLite): account, persona, Javelin, inventario.

Lo schema e' volutamente generico: i dati di gioco veri (loadout, componenti,
progressione) erano gestiti dai servizi BioWare e il loro formato e' ignoto.
La colonna `data` (JSON) permette di salvare cio' che si scopre senza
dover migrare lo schema a ogni passo.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    email       TEXT UNIQUE,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS personas (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id  INTEGER NOT NULL REFERENCES accounts(id),
    name        TEXT UNIQUE NOT NULL,
    data        TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS javelins (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    persona_id  INTEGER NOT NULL REFERENCES personas(id),
    kind        TEXT NOT NULL,           -- ranger / colossus / storm / interceptor
    data        TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS inventory (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    persona_id  INTEGER NOT NULL REFERENCES personas(id),
    item_key    TEXT NOT NULL,
    quantity    INTEGER NOT NULL DEFAULT 1,
    data        TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS currencies (
    persona_id  INTEGER NOT NULL REFERENCES personas(id),
    currency    TEXT NOT NULL,
    amount      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (persona_id, currency)
);
CREATE TABLE IF NOT EXISTS kv (
    persona_id  INTEGER NOT NULL,
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,
    PRIMARY KEY (persona_id, key)
);
"""


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._lock = threading.Lock()

    def get_or_create_account(self, email: str) -> int:
        with self._lock, self.conn:
            row = self.conn.execute("SELECT id FROM accounts WHERE email=?", (email,)).fetchone()
            if row:
                return row["id"]
            return self.conn.execute(
                "INSERT INTO accounts(email, created_at) VALUES (?, ?)", (email, time.time())
            ).lastrowid

    def get_or_create_persona(self, account_id: int, name: str) -> sqlite3.Row:
        with self._lock, self.conn:
            row = self.conn.execute(
                "SELECT * FROM personas WHERE account_id=? AND name=?", (account_id, name)
            ).fetchone()
            if row:
                return row
            pid = self.conn.execute(
                "INSERT INTO personas(account_id, name) VALUES (?, ?)", (account_id, name)
            ).lastrowid
            return self.conn.execute("SELECT * FROM personas WHERE id=?", (pid,)).fetchone()

    # ------------------------------------------------------------------ #
    # Query generiche usate da profile.py e dal pannello admin
    # ------------------------------------------------------------------ #
    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self._lock, self.conn:
            return self.conn.execute(sql, params).lastrowid

    def kv_get(self, persona_id: int, key: str, default=None):
        row = self.conn.execute(
            "SELECT value FROM kv WHERE persona_id=? AND key=?", (persona_id, key)
        ).fetchone()
        return json.loads(row["value"]) if row else default

    def kv_set(self, persona_id: int, key: str, value) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO kv(persona_id, key, value) VALUES (?, ?, ?) "
                "ON CONFLICT(persona_id, key) DO UPDATE SET value=excluded.value",
                (persona_id, key, json.dumps(value)),
            )
