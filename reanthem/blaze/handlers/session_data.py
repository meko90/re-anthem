"""Strutture di sessione utente condivise da Auth, Util e UserSessions.

Adattato da anthem-serv (KingSplugorf), con il permesso dell'autore: campi e
valori verificati da anthem-serv con il client reale di Anthem.
"""
from __future__ import annotations

import time

from ..components import Component
from ..tdf import TdfMap, TdfStruct, TdfType, TdfUnion

SESSION_OBJECT_TYPE = 2
PLATFORM_PC = 4
NAMESPACE = "cem_ea_id"

# Notifiche UserSessions
NOTIFY_SESSION_KEY = 0x01
NOTIFY_EXTENDED_DATA = 0x02
NOTIFY_EXTENDED_DATA_ATTRIBUTE = 0x05
NOTIFY_HARDWARE_FLAGS = 0x08


def player_mail(name: str) -> str:
    return f"{name.lower()}@reanthem.local"


def session_object_id(pid: int) -> tuple[int, int, int]:
    return (Component.USER_SESSIONS, SESSION_OBJECT_TYPE, pid)


def user_identification(pid: int, name: str) -> TdfStruct:
    return (TdfStruct()
            .int("AID", pid)
            .int("ALOC", 0)
            .blob("EXBB", b"")
            .int("EXID", pid)
            .int("ID", pid)
            .str("NAME", name)
            .str("NASP", NAMESPACE)
            .int("ORIG", pid)
            .int("PIDI", 0))


def session_data(pid: int, name: str, address=None, with_user: bool = False) -> TdfStruct:
    """Dati estesi della sessione. `address` e' l'unione ADDR inviata dal client
    (updateNetworkInfo) oppure None (unione non impostata)."""
    s = TdfStruct()
    s.union("ADDR", address if isinstance(address, TdfUnion) else TdfUnion())
    s.str("BPS", "").str("CTY", "")
    s.int_list("CVAR", [])
    s.map("DMAP", TdfMap(TdfType.INT, TdfType.INT, {}))
    s.int("HWFG", 0).str("ISP", "")
    s.struct("QDAT", TdfStruct().int("BWHR", 0).int("DBPS", 0).int("NAHR", 0).int("NATT", 0).int("UBPS", 0))
    s.str("TZ", "").int("UATT", 0)
    if with_user:
        # con l'utente, ULST e' una lista di interi; senza, un ObjectId (come nel server originale)
        s.int_list("ULST", list(session_object_id(pid)))
        s.struct("USER", user_identification(pid, name))
    else:
        s.fields["ULST"] = (TdfType.OBJECT_ID, session_object_id(pid))
    return s


def hardware_flags(pid: int, name: str) -> TdfStruct:
    now = int(time.time())
    s = (TdfStruct()
         .int("1CON", 0).int("ALOC", 0).int("BUID", pid))
    s.fields["CGID"] = (TdfType.OBJECT_ID, session_object_id(pid))
    return (s.str("DSNM", name).int("FRST", 0).str("KEY", "0")
            .int("LAST", now).int("LLOG", now).str("MAIL", player_mail(name))
            .str("NASP", NAMESPACE).int("PID", pid).int("PLAT", PLATFORM_PC)
            .int("UID", pid).int("USTP", 0).int("XREF", pid))
