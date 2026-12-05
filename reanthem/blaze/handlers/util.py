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
from ..router import handler, register_acks, registered
from ..tdf import TdfMap, TdfStruct, TdfType

BLAZE_SERVER_VERSION = "Blaze 15.1.1.7.5"   # valore atteso dal client (confermato)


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
    components = sorted({comp for comp, _ in registered()})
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
    # Il server originale invia anche alcune notifiche dopo postAuth:
    # da aggiungere quando ne conosceremo il contenuto dalle catture.
    return (TdfStruct()
            .struct("TELE", TdfStruct().int("SDLY", 15000).str("STIM", "Default"))
            .struct("TICK", TdfStruct())
            .struct("UROP", TdfStruct()))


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
