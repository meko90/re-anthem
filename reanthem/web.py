"""Tipi comuni per le app HTTP (separati per evitare import circolari)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

Response = tuple[int, str, bytes]


@dataclass
class HttpRequest:
    method: str
    path: str            # senza query string
    query: str
    headers: dict
    body: bytes
    client_ip: str

    def json(self):
        return json.loads(self.body) if self.body else {}


App = Callable[[HttpRequest], Response]


def json_response(status: int, obj) -> Response:
    return status, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False, default=str).encode()
