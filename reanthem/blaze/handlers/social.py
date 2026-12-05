"""UserSessions (0x7802) e Association lists (0x0019).

ID confermati da anthem-serv. La struttura completa di USER/EDAT non e'
documentata: inviamo i campi noti (ID, NAME, NASP) e completeremo dalle catture.
"""
from __future__ import annotations

from ..components import Component
from ..router import handler, register_acks
from ..tdf import TdfList, TdfStruct, TdfType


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


register_acks(Component.USER_SESSIONS, 0x08, 0x14)
register_acks(Component.ASSOCIATION_LISTS, 0x01, 0x02, 0x03, 0x04, 0x05, 0x07, 0x08, 0x0A)
