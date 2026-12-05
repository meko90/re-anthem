"""Configurazione caricata da config.json (con valori di default)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Config:
    server_name: str = "Re-Anthem"

    # Indirizzo pubblico comunicato al client (redirector -> Blaze, Blaze -> BIGS)
    public_host: str = "127.0.0.1"
    bind_host: str = "0.0.0.0"

    # Anthem contatta il redirector su spring18.gosredirector.ea.com:42230 (HTTPS)
    redirector_hostname: str = "spring18.gosredirector.ea.com"
    redirector_port: int = 42230
    blaze_port: int = 10041
    http_port: int = 8080          # BIGS + /admin

    # Anthem usa Fire2 (confermato). "legacy" resta per test/altri client.
    framing: str = "fire2"

    # TLS: Anthem usa TLS 1.2 su redirector e Blaze. Senza certificato i
    # server ascoltano in chiaro (utile con test_client o un proxy di cattura).
    tls_cert: str = ""
    tls_key: str = ""

    # Mod pack server-side applicati in ordine (cartelle in data/mods/).
    # E' il meccanismo delle "patch" di Re-Anthem: vedi docs/MODDING.md
    mods: list = field(default_factory=list)

    database: str = "data/reanthem.db"
    capture_dir: str = "captures"
    log_level: str = "INFO"

    # Pannello /admin: sempre accessibile da localhost. Per l'accesso remoto
    # imposta un token lungo e casuale e invialo nell'header X-Admin-Token.
    admin_token: str = ""

    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path = "config.json") -> "Config":
        p = Path(path)
        if not p.exists():
            return cls()
        data = json.loads(p.read_text(encoding="utf-8"))
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    @property
    def bigs_url(self) -> str:
        return f"http://{self.public_host}:{self.http_port}"

    def save(self, path: str | Path = "config.json") -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
