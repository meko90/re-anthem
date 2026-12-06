"""Servizi web BioWare ("BIGS") ricostruiti.

Adattato da anthem-serv (KingSplugorf), con il permesso dell'autore: i formati
di token, personaggi e salvataggi sono quelli verificati da anthem-serv con il
client reale (vedi CREDITS.md). Le altre route restano punti di partenza da
confermare con le catture.

Il client scopre questi servizi tramite fetchClientConfig (blaze/handlers/util.py).
Ogni dato di gioco servito da qui passa dal sistema di mod (mods.py).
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
from urllib.parse import parse_qs

from .mods import load_layered
from .web import HttpRequest, Response, json_response

log = logging.getLogger("bigs")

TOKEN_LIFETIME = 86400  # secondi (confermato)
PREFIXES = ("/nucleus", "/auth")
GENDERS = ("Male", "Female")

# Configurazioni di gioco servite da /api/gameconfig/<nome> (confermate)
GAMECONFIG_NAMES = {
    "config", "loottables", "recipes", "infusions", "salvage", "tuning", "mutators",
    "factionrewards", "weatherevents", "initialweatherstates",
}


# --------------------------------------------------------------------------- #
# Token in formato JWT, firmati HMAC con un segreto locale
# --------------------------------------------------------------------------- #
def _secret(path: str = "data/server_secret") -> bytes:
    p = Path(path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(secrets.token_hex(32), encoding="utf-8")
    return p.read_text(encoding="utf-8").strip().encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def issue_token(persona_id: int | None, secret: bytes, usage: str = "access") -> str:
    now = int(time.time())
    pid = int(persona_id or 0)
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    # campi come in anthem-serv: sub/pid testuali, psid numerico, usage, iat, exp
    payload = _b64(json.dumps({"iss": "re-anthem", "sub": str(pid), "pid": str(pid), "psid": pid,
                               "usage": usage, "iat": now, "exp": now + TOKEN_LIFETIME}).encode())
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


def _persona_for(services, req: HttpRequest) -> int | None:
    auth = req.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        claims = verify_token(auth[7:].strip(), _secret())
        if claims and claims.get("sub", "0") != "0":
            return int(claims["sub"])
    return services.last_login_by_ip.get(req.client_ip)


def _form(body: bytes) -> dict:
    return {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}


# --------------------------------------------------------------------------- #
# Piloti (personaggi) - piu' piloti per persona, come nel gioco
# --------------------------------------------------------------------------- #
def _pilots(services, persona_id: int) -> list[dict]:
    db = services.db
    pilots = db.kv_get(persona_id, "pilots")
    if pilots is None:
        rows = db.query("SELECT name FROM personas WHERE id=?", (persona_id,))
        if not rows:
            return []
        pilots = [{"id": "1", "name": rows[0]["name"], "gender": "", "appearance": ""}]
        db.kv_set(persona_id, "pilots", pilots)
    return pilots


def _save_pilots(services, persona_id: int, pilots: list[dict]) -> None:
    services.db.kv_set(persona_id, "pilots", pilots)


def level_for_xp(services, xp: int) -> int:
    """Soglie XP dei livelli 2..N da data/gameconfig/pilot_levels.json (+ mod).
    I valori reali stanno nei dati del gioco: Re-Anthem non li distribuisce.
    Senza file, il livello resta quello salvato nel profilo."""
    thresholds = load_layered(services.config, "gameconfig/pilot_levels.json", default=[])
    if not isinstance(thresholds, list) or not thresholds:
        return 0
    return 1 + sum(1 for t in thresholds if xp >= int(t))


def _dto(services, persona_id: int, pilot: dict) -> dict:
    xp = int(services.db.kv_get(persona_id, f"xp:{pilot['id']}", 0))
    level = level_for_xp(services, xp) or int(services.db.kv_get(persona_id, "pilot_level", 1))
    return {
        "skills": [],
        "name": pilot["name"],
        "gender": pilot.get("gender", ""),
        "xp": xp,
        "level": level,
        "playTime": int(services.db.kv_get(persona_id, f"playtime:{pilot['id']}", 0)),
        "appearanceData": pilot.get("appearance", ""),
        "lancerName": pilot["name"],
    }


def _entry(services, persona_id: int, pilot: dict) -> dict:
    return {"character": _dto(services, persona_id, pilot), "characterId": str(pilot["id"])}


def _create_pilot(services, persona_id: int, body: dict) -> dict:
    fields = body.get("character") if isinstance(body.get("character"), dict) else body
    pilots = _pilots(services, persona_id)
    used = {str(p["id"]) for p in pilots}
    index = len(pilots) + 1
    while str(index) in used:
        index += 1
    default_name = pilots[0]["name"] if pilots else f"Freelancer{persona_id}"
    pilot = {"id": str(index), "name": default_name, "gender": "", "appearance": ""}
    name = fields.get("name")
    if isinstance(name, str) and name.strip():
        if len(name) > 64 or any(ord(c) < 32 for c in name):
            raise ValueError("il nome del pilota deve avere al massimo 64 caratteri, senza caratteri di controllo")
        pilot["name"] = name.strip()
    if fields.get("gender") in GENDERS:
        pilot["gender"] = fields["gender"]
    if isinstance(fields.get("appearanceData"), str):
        pilot["appearance"] = fields["appearanceData"]
    pilots.append(pilot)
    _save_pilots(services, persona_id, pilots)
    return pilot


# --------------------------------------------------------------------------- #
# Persistenza: elenco di elementi {DefinitionId, RegisteredDefPropArray, ...}
# --------------------------------------------------------------------------- #
def _merge_persistence(current: list, changes: list) -> list:
    """Sostituisce gli elementi con lo stesso DefinitionId e aggiunge i nuovi."""
    by_id = {e.get("DefinitionId"): i for i, e in enumerate(current) if isinstance(e, dict)}
    out = list(current)
    for change in changes:
        if not isinstance(change, dict):
            continue
        key = change.get("DefinitionId")
        if key in by_id:
            out[by_id[key]] = change
        else:
            by_id[key] = len(out)
            out.append(change)
    return out


# --------------------------------------------------------------------------- #
# Router
# --------------------------------------------------------------------------- #
R_CHARS = re.compile(r"^/api/character/(\d+)/characters(?:/(active|[\w-]+))?(?:/(gender|appearance|name))?$")
R_PERSIST = re.compile(r"^/api/character/([\w-]+)/persistence$")
R_GAMECONFIG = re.compile(r"^/api/gameconfig/([a-z]+)(?:/([\w-]+))?$")
R_LIVESTRINGS = re.compile(r"^/api/localization/([\w-]+)/livestrings$")


def handle(services, req: HttpRequest) -> Response | None:
    path = req.path
    for prefix in PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            path = path[len(prefix):] or "/"
            break
    secret = _secret()

    # --- token -------------------------------------------------------------
    if path == "/" and req.method == "GET":
        return json_response(200, {})
    if path == "/" and req.method == "POST":           # scambio di token
        pid = _persona_for(services, req)
        return json_response(200, {"token": issue_token(pid, secret, "bigs"),
                                   "expires": TOKEN_LIFETIME, "expiresInSec": TOKEN_LIFETIME})
    if path == "/token" and req.method == "POST":
        pid = _persona_for(services, req)
        return json_response(200, {
            "access_token": issue_token(pid, secret, "access"), "token_type": "Bearer",
            "expires_in": TOKEN_LIFETIME, "refresh_token": issue_token(pid, secret, "refresh"),
            "id_token": issue_token(pid, secret, "identity")})
    if path == "/connect/token" and req.method == "POST":
        # Il client cerca nel testo i motivi esatti '"access_token" : "' e
        # '"expires_in" : ' con gli spazi: il JSON va scritto a mano cosi'.
        log.info("connect/token grant_type=%s", _form(req.body).get("grant_type", ""))
        token = issue_token(_persona_for(services, req), secret, "server")
        body = (f'{{"access_token" : "{token}", "token_type" : "Bearer", '
                f'"expires_in" : {TOKEN_LIFETIME}}}')
        return 200, "application/json", body.encode()

    if path == "/ebs":
        return json_response(200, {})

    # --- piloti ------------------------------------------------------------
    m = R_CHARS.match(path)
    if m:
        persona_id, sub, field = int(m.group(1)), m.group(2), m.group(3)
        pilots = _pilots(services, persona_id)
        if not pilots and not (req.method == "POST" and not sub):
            return json_response(200, {})
        if not sub:
            if req.method == "GET":
                return json_response(200, {"characters": [_entry(services, persona_id, p) for p in pilots]})
            if req.method == "POST":
                try:
                    body = req.json() if req.body else {}
                except json.JSONDecodeError:
                    return json_response(400, {"error": "JSON non valido"})
                if not isinstance(body, dict):
                    return json_response(400, {"error": "atteso un oggetto"})
                try:
                    pilot = _create_pilot(services, persona_id, body)
                except ValueError as e:
                    return json_response(400, {"error": str(e)})
                return json_response(200, _entry(services, persona_id, pilot))
        elif sub == "active" and req.method == "GET" and not field:
            return json_response(200, _entry(services, persona_id, pilots[0]))
        else:
            pilot = next((p for p in pilots if str(p["id"]) == sub), None)
            if field and req.method in ("PUT", "POST"):
                key = {"gender": "gender", "appearance": "appearanceData", "name": "name"}[field]
                try:
                    data = req.json()
                except json.JSONDecodeError:
                    data = {}
                value = data.get(key) if isinstance(data, dict) else None
                if pilot is not None and isinstance(value, str):
                    pilot["appearance" if field == "appearance" else field] = value
                    _save_pilots(services, persona_id, pilots)
                return json_response(200, {})
            if req.method == "GET" and not field:
                return json_response(200, {"character": _dto(services, persona_id, pilot)} if pilot else {})

    # --- persistenza -------------------------------------------------------
    m = R_PERSIST.match(path)
    if m:
        character = m.group(1)
        persona_id = _persona_for(services, req) or 0
        key = f"persistence:{character}"
        if req.method == "GET":
            elements = services.db.kv_get(persona_id, key, [])
            return json_response(200, {"persistenceJsonData": json.dumps(elements),
                                       "serverEpochTime": int(time.time())})
        if req.method == "PUT":
            try:
                request = req.json()
            except json.JSONDecodeError:
                request = {}
            try:
                changes = json.loads(request.get("persistenceJsonProp") or "[]")
            except (json.JSONDecodeError, TypeError):
                changes = []
            if isinstance(changes, list) and changes:
                current = services.db.kv_get(persona_id, key, [])
                services.db.kv_set(persona_id, key, _merge_persistence(current, changes))
            return json_response(200, {"transactionId": request.get("transactionId"),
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
