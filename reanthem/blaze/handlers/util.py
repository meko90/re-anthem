"""Componente Util (0x0009).

Comandi e tag principali confermati da anthem-serv (vedi docs/PROTOCOLLO_ANTHEM.md).
I valori sono nostri; dove il formato esatto non e' noto e' indicato.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from ...mods import mod_overlay
from ..components import Component
from ..router import handler, register_acks
from ..tdf import TdfMap, TdfStruct, TdfType
from . import session_data as sd

BLAZE_SERVER_VERSION = "Blaze 15.1.1.7.5"   # valore atteso dal client (confermato)
# Componenti dichiarati in preAuth (CIDS), come il server di anthem-serv
SUPPORTED_COMPONENTS = [0x0001, 0x0004, 0x0007, 0x0009, 0x000A, 0x000B, 0x000F, 0x0019, 0x001C, 0x7802]


def _str_map(d: dict) -> TdfMap:
    return TdfMap(TdfType.STRING, TdfType.STRING, {str(k): str(v) for k, v in d.items()})


def service_urls(cfg) -> dict:
    """URL dei servizi BIGS che il client usa dopo il login."""
    base = cfg.bigs_url
    return {
        "bigs_auth_url": f"{base}/auth",
        "bigs_default_url": base,
        "bigs_ebs_url": f"{base}/ebs",
        "bigs_env_name": "prod",
        "nucleus_url": f"{base}/nucleus",
        "telemetry_env": "prod",
        "telemetry_url": "",
        "thor_url": "",
        "lcu_patch_server": "",
        "lcu_patch_directory": "",
    }


@handler(Component.UTIL, 0x02)
async def ping(session, req):
    return TdfStruct().int("TIME", int(time.time()))


@handler(Component.UTIL, 0x07)
async def pre_auth(session, req):
    cfg = session.services.config
    session.data["preauth"] = req.to_python()
    components = SUPPORTED_COMPONENTS
    conf = _str_map({
        "connIdleTimeout": "40s",
        "defaultRequestTimeout": "20s",
        "pingPeriod": "20s",
        "nucleusConnectTrusted": f"{cfg.bigs_url}/nucleus",
    })
    return (TdfStruct()
            .str("ASRC", "anthem")
            .int_list("CIDS", components)
            .str("CLID", cfg.server_name)
            .struct("CONF", TdfStruct().map("CONF", conf))
            .str("ESRC", "anthem")
            .str("INST", "anthem-1-pc")
            .str("NASP", "cem_ea_id")
            .str("PLAT", "pc")
            # QOSS: struttura QoS - contenuto esatto non documentato, lasciata vuota
            .struct("QOSS", TdfStruct())
            .str("RSRC", "anthem")
            .str("SVER", BLAZE_SERVER_VERSION))


@handler(Component.UTIL, 0x08)
async def post_auth(session, req):
    # Adattato da anthem-serv (KingSplugorf): attributo dei dati estesi PRIMA
    # della risposta, dati estesi della sessione (con l'utente) DOPO.
    pid, name = session.persona_id or 0, session.persona_name or ""
    await session.notify(Component.USER_SESSIONS, sd.NOTIFY_EXTENDED_DATA_ATTRIBUTE,
                         TdfStruct().int("FLGS", 3).int("ID", pid))
    session.notify_after(Component.USER_SESSIONS, sd.NOTIFY_EXTENDED_DATA,
                         TdfStruct().struct("DATA", sd.session_data(pid, name, None, with_user=True)))
    tele = TdfStruct()
    for tag, value in (("ADRS", ""), ("ANON", 0), ("DISA", ""), ("EDCT", 0), ("FILT", ""), ("LOC", 0),
                       ("MINR", 0), ("NOOK", ""), ("PORT", 0), ("SDLY", 15000), ("SESS", ""), ("SKEY", ""),
                       ("SPCT", 0), ("STIM", "Default"), ("SVNM", "")):
        tele.str(tag, value) if isinstance(value, str) else tele.int(tag, value)
    return (TdfStruct()
            .struct("TELE", tele)
            .struct("TICK", TdfStruct().str("ADRS", "").int("PORT", 0).str("SKEY", ""))
            .struct("UROP", TdfStruct().int("TMOP", 0).int("UID", pid)))


@handler(Component.UTIL, 0x01)
async def fetch_client_config(session, req):
    cfid = str(req.get("CFID", ""))
    values: dict = {}
    if cfid == "IdentityParams" or cfid.startswith("AnthemMain"):
        values.update(service_urls(session.services.config))
    # Override locali: data/client_config/<CFID>.json, poi i mod pack attivi
    p = Path("data/client_config") / f"{cfid}.json"
    if p.exists():
        values.update(json.loads(p.read_text(encoding="utf-8")))
    values.update(mod_overlay(session.services.config, f"client_config/{cfid}.json"))
    return TdfStruct().map("CONF", _str_map(values))


register_acks(Component.UTIL, 0x05, 0x16)
