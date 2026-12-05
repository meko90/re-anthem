"""Registrazione di ogni pacchetto (grezzo + decodificato) in JSONL.

E' lo strumento principale della fase di ricerca: ogni comando che il
client invia e che non sappiamo ancora gestire finisce qui, pronto per
essere analizzato e trasformato in un handler.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .blaze import tdf
from .blaze.components import describe
from .blaze.packet import Packet


class CaptureLog:
    def __init__(self, directory: str):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.path = self.dir / f"session-{stamp}.jsonl"
        self._lock = threading.Lock()

    def _write(self, record: dict) -> None:
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock, self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def packet(self, direction: str, peer: str, p: Packet) -> None:
        try:
            decoded = tdf.decode(p.payload).to_python()
            err = None
        except Exception as e:  # payload non TDF o tipo sconosciuto
            decoded, err = None, str(e)
        self._write({
            "t": time.time(), "kind": "blaze", "dir": direction, "peer": peer,
            "cmd": describe(p.component, p.command),
            "component": p.component, "command": p.command,
            "msg_type": int(p.msg_type), "msg_id": p.msg_id, "error": p.error,
            "payload_hex": p.payload.hex(), "decoded": decoded, "decode_error": err,
        })

    def raw(self, direction: str, peer: str, data: bytes, note: str = "") -> None:
        self._write({"t": time.time(), "kind": "raw", "dir": direction, "peer": peer,
                     "note": note, "hex": data.hex()})

    def http(self, record: dict) -> None:
        self._write({"t": time.time(), "kind": "http", **record})
