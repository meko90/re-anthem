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
from . import session_data as sd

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
    # Formato adattato da anthem-serv (KingSplugorf): notifica dei flag hardware
    # PRIMA della risposta, poi la risposta con SESS/PDTL.
    _, persona = login_session(session, _identity(session, req))
    pid, name = persona["id"], persona["name"]
    await session.notify(Component.USER_SESSIONS, sd.NOTIFY_HARDWARE_FLAGS, sd.hardware_flags(pid, name))
    pdtl = (TdfStruct()
            .str("DSNM", name).int("LAST", 0).int("PID", pid)
            .int("PLAT", sd.PLATFORM_PC).int("STAS", 0).int("XREF", pid))
    sess = (TdfStruct()
            .int("1CON", 0).int("BUID", pid).int("FRST", 0).str("KEY", "0")
            .int("LLOG", int(time.time())).str("MAIL", sd.player_mail(name))
            .struct("PDTL", pdtl).int("UID", pid))
    return (TdfStruct()
            .int("CNTX", 0).int("ERRC", 0).str("SKEY", "0").int("ANON", 0).int("NTOS", 0)
            .struct("SESS", sess).int("SPAM", 0).int("UNDR", 0))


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
