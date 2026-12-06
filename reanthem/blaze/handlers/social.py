"""UserSessions (0x7802) e Association lists (0x0019).

ID confermati da anthem-serv. La struttura completa di USER/EDAT non e'
documentata: inviamo i campi noti (ID, NAME, NASP) e completeremo dalle catture.
"""
from __future__ import annotations

from ..components import Component
from ..router import handler, register_acks
from ..tdf import TdfList, TdfStruct, TdfType
from . import session_data as sd


def _user(row) -> TdfStruct:
    return (TdfStruct()
            .int("EXID", row["id"])
            .int("ID", row["id"])
            .str("NAME", row["name"])
            .str("NASP", "cem_ea_id"))


@handler(Component.USER_SESSIONS, 0x0D)
async def lookup_users(session, req):
    rows = session.services.db.query("SELECT id, name FROM personas ORDER BY id")
    users = [TdfStruct().struct("EDAT", TdfStruct()).struct("USER", _user(r)) for r in rows]
    return TdfStruct().list("ULST", TdfList(TdfType.STRUCT, users))


@handler(Component.ASSOCIATION_LISTS, 0x06)
async def get_lists(session, req):
    # Lista amici = gli altri personaggi del server (come fa anthem-serv).
    rows = session.services.db.query("SELECT id, name FROM personas WHERE id != ? ORDER BY id",
                                     (session.persona_id or -1,))
    members = [TdfStruct().struct("LMID", TdfStruct().struct("USER", _user(r))) for r in rows]
    friend_list = (TdfStruct()
                   .struct("INFO", TdfStruct().str("NAME", "friendList"))
                   .list("MEML", TdfList(TdfType.STRUCT, members))
                   .int("OFRC", 0)
                   .int("TOCT", len(members)))
    return TdfStruct().list("LMAP", TdfList(TdfType.STRUCT, [friend_list]))


@handler(Component.USER_SESSIONS, 0x14)
async def update_network_info(session, req):
    # Adattato da anthem-serv (KingSplugorf): risposta vuota, poi notifica della
    # chiave di sessione con l'indirizzo che il client ha dichiarato (INFO.ADDR).
    info = req.get("INFO")
    address = info.get("ADDR") if isinstance(info, TdfStruct) else None
    pid = session.persona_id or 0
    session.notify_after(Component.USER_SESSIONS, sd.NOTIFY_SESSION_KEY,
                         TdfStruct()
                         .struct("DATA", sd.session_data(pid, session.persona_name or "", address, False))
                         .int("SUBS", 1)
                         .int("USID", pid))
    return None


register_acks(Component.USER_SESSIONS, 0x08)
register_acks(Component.ASSOCIATION_LISTS, 0x01, 0x02, 0x03, 0x04, 0x05, 0x07, 0x08, 0x0A)
