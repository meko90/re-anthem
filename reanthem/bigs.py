"""Servizi web BioWare ("BIGS") ricostruiti.

Il client li scopre tramite fetchClientConfig (vedi blaze/handlers/util.py).
Percorsi confermati da anthem-serv (docs/PROTOCOLLO_ANTHEM.md). Il FORMATO
ESATTO dei JSON di risposta non e' documentato pubblicamente: quello qui e'
un punto di partenza da correggere confrontandolo con cio' che il client
invia e si aspetta (le richieste sono tutte nelle catture).

Ogni dato di gioco servito da qui passa dal sistema di mod (mods.py): e' cosi'
che Re-Anthem permette di modificare loot, bilanciamento, meteo, ricompense...
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from pathlib import Path

from .mods import load_layered
from .web import HttpRequest, Response, json_response

log = logging.getLogger("bigs")

TOKEN_LIFETIME = 86400  # secondi (confermato)
PREFIXES = ("/nucleus", "/auth")

# Configurazioni di gioco servite da /api/gameconfig/<nome> (confermate)
GAMECONFIG_NAMES = {
    "config", "loottables", "recipes", "infusions", "salvage", "tuning", "mutators",
    "factionrewards", "weatherevents", "initialweatherstates",
}


# --------------------------------------------------------------------------- #
# Token (in stile JWT, firmati HMAC con un segreto locale)
# --------------------------------------------------------------------------- #
def _secret(path: str = "data/server_secret") -> bytes:
    p = Path(path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(secrets.token_hex(32), encoding="utf-8")
    return p.read_text(encoding="utf-8").strip().encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def issue_token(persona_id: int | None, secret: bytes) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"sub": str(persona_id or 0), "iss": "re-anthem",
                               "exp": int(time.time()) + TOKEN_LIFETIME}).encode())
    sig = _b64(hmac.new(secret, f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def verify_token(token: str, secret: bytes) -> dict | None:
    try:
        header, payload, sig = token.split(".")
        expected = _b64(hmac.new(secret, f"{header}.{payload}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return claims if claims.get("exp", 0) > time.time() else None
    except (ValueError, json.JSONDecodeError):
        return None


# --------------------------------------------------------------------------- #
# Personaggi
# --------------------------------------------------------------------------- #
def _character(services, persona_id: int) -> dict | None:
    rows = services.db.query("SELECT * FROM personas WHERE id=?", (persona_id,))
    if not rows:
        return None
    p = rows[0]
    db = services.db
    return {
        "id": p["id"],
        "personaId": p["id"],
        "name": db.kv_get(p["id"], "character_name", p["name"]),
        "lancerName": p["name"],
        "level": db.kv_get(p["id"], "pilot_level", 1),
        "gender": db.kv_get(p["id"], "gender", 0),
        "appearance": db.kv_get(p["id"], "appearance", {}),
    }


def _persona_for(services, req: HttpRequest) -> int | None:
    auth = req.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        claims = verify_token(auth[7:].strip(), _secret())
        if claims and claims.get("sub", "0") != "0":
            return int(claims["sub"])
    return services.last_login_by_ip.get(req.client_ip)


# --------------------------------------------------------------------------- #
# Router
# --------------------------------------------------------------------------- #
R_CHARS = re.compile(r"^/api/character/(\d+)/characters(?:/(active|\d+))?(?:/(gender|appearance|name))?$")
R_PERSIST = re.compile(r"^/api/character/(\d+)/persistence$")
R_GAMECONFIG = re.compile(r"^/api/gameconfig/([a-z]+)(?:/([\w-]+))?$")
R_LIVESTRINGS = re.compile(r"^/api/localization/([\w-]+)/livestrings$")


def handle(services, req: HttpRequest) -> Response | None:
    path = req.path
    for prefix in PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            path = path[len(prefix):] or "/"
            break

    # --- token -------------------------------------------------------------
    if req.method == "POST" and path in ("/", "/token", "/connect/token"):
        pid = services.last_login_by_ip.get(req.client_ip)
        token = issue_token(pid, _secret())
        return json_response(200, {"access_token": token, "token_type": "Bearer",
                                   "expires_in": TOKEN_LIFETIME, "id_token": token})

    if path == "/ebs":
        return json_response(200, {})

    # --- personaggi ----------------------------------------------------------
    m = R_CHARS.match(path)
    if m:
        persona_id, sub, field = int(m.group(1)), m.group(2), m.group(3)
        ch = _character(services, persona_id)
        if ch is None:
            return json_response(404, {"error": "personaggio inesistente"})
        if field and req.method in ("PUT", "POST"):
            key = {"name": "character_name", "gender": "gender", "appearance": "appearance"}[field]
            data = req.json()
            value = data.get(field, data) if isinstance(data, dict) else data
            services.db.kv_set(persona_id, key, value)
            return json_response(200, _character(services, persona_id))
        if req.method == "GET":
            return json_response(200, ch if sub else [ch])
        if req.method == "POST" and not sub:
            return json_response(200, ch)   # un solo personaggio per persona, per ora

    m = R_PERSIST.match(path)
    if m:
        cid = int(m.group(1))
        if req.method == "GET":
            return json_response(200, services.db.kv_get(cid, "persistence", {}))
        if req.method == "PUT":
            services.db.kv_set(cid, "persistence", req.json())
            return json_response(200, {"transactionId": secrets.token_hex(8),
                                       "serverEpochTime": int(time.time())})

    # --- dati di gioco (moddabili) ------------------------------------------
    m = R_GAMECONFIG.match(path)
    if m and req.method == "GET":
        name, arg = m.group(1), m.group(2)
        if name in GAMECONFIG_NAMES and not arg:
            return json_response(200, load_layered(services.config, f"gameconfig/{name}.json"))
        if name in ("weather", "questreward") and arg:
            return json_response(200, load_layered(services.config, f"gameconfig/{name}/{arg}.json"))

    m = R_LIVESTRINGS.match(path)
    if m and req.method == "GET":
        return json_response(200, load_layered(services.config, f"localization/{m.group(1)}.json"))

    return None   # non gestito: passa alle route statiche / catch-all (e finisce nelle catture)
