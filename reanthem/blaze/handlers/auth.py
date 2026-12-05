"""Componente Authentication (0x0001).

Server privato: nessun account EA. Il login accetta chiunque e crea un
account locale. ID comandi confermati da anthem-serv; i tag dei campi
principali (SESS, PDTL, NLST...) idem. Campi non documentati sono omessi.
"""
from __future__ import annotations

import time

from ..components import Component
from ..router import handler
from ..tdf import TdfList, TdfStruct, TdfType

ENTITLEMENT_GROUPS = ("Anthem1PC", "Anthem1GEN")   # confermati
RELEASE_DATE = "2019-02-22T00:00Z"


def _identity(session, req) -> str:
    # Il client invia un token EA ormai non verificabile: lo usiamo solo come
    # chiave stabile dell'account. In mancanza, l'IP del client.
    for tag in ("MAIL", "AUTH", "TOKN", "PNAM"):
        v = req.get(tag)
        if isinstance(v, str) and v:
            return f"{tag.lower()}:{v[:64]}"
    return f"guest:{session.peer.rsplit(':', 1)[0]}"


def _persona_struct(pid: int, name: str) -> TdfStruct:
    return (TdfStruct()
            .str("DSNM", name)
            .int("LAST", int(time.time()))
            .int("PID", pid)
            .int("STAS", 0)
            .int("XREF", 0)
            .int("XTYP", 0))


def login_session(session, identity: str):
    db = session.services.db
    account_id = db.get_or_create_account(identity)
    existing = db.query("SELECT * FROM personas WHERE account_id=? ORDER BY id LIMIT 1", (account_id,))
    persona = existing[0] if existing else db.get_or_create_persona(account_id, f"Freelancer{account_id}")
    session.services.profiles.ensure_starter(persona["id"])
    session.account_id = account_id
    session.persona_id = persona["id"]
    session.persona_name = persona["name"]
    session.services.last_login_by_ip[session.peer.rsplit(":", 1)[0]] = persona["id"]
    return account_id, persona


@handler(Component.AUTHENTICATION, 0x0A)
async def login(session, req):
    account_id, persona = login_session(session, _identity(session, req))
    now = int(time.time())
    sess = (TdfStruct()
            .int("BUID", persona["id"])
            .str("DSNM", persona["name"])
            .int("FRST", 0)
            .str("KEY", f"reanthem-{account_id}-{now}")
            .int("LAST", now)
            .int("LLOG", now)
            .str("MAIL", f"{persona['name'].lower()}@reanthem.local")
            .struct("PDTL", _persona_struct(persona["id"], persona["name"]))
            .int("PID", persona["id"])
            .int("UID", account_id))
    return (TdfStruct()
            .int("ANON", 0)
            .int("ERRC", 0)
            .int("NTOS", 0)
            .struct("SESS", sess)
            .str("SKEY", "0")
            .int("SPAM", 0)
            .int("UNDR", 0))


@handler(Component.AUTHENTICATION, 0x1D)
async def list_entitlements(session, req):
    items = [(TdfStruct()
              .str("GDAY", RELEASE_DATE)
              .str("GNAM", group)
              .int("ID", i + 1)
              .int("STAT", 1)
              .str("TAG", "ONLINE_ACCESS"))
             for i, group in enumerate(ENTITLEMENT_GROUPS)]
    return TdfStruct().list("NLST", TdfList(TdfType.STRUCT, items))


@handler(Component.AUTHENTICATION, 0x46)
async def get_user_access_token(session, req):
    return (TdfStruct()
            .str("ATOK", f"reanthem-token-{session.persona_id or 0}")
            .str("CLID", session.services.config.server_name))
