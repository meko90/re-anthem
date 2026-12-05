"""ID dei componenti e comandi Blaze di Anthem.

`confirmed=True`: ID confermato da un'implementazione testata col client reale
di Anthem (anthem-serv, vedi docs/PROTOCOLLO_ANTHEM.md). Non ancora verificato
da noi sul nostro client 1.7.0: lo diventa quando compare nelle nostre catture.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Cmd:
    component: int
    command: int
    name: str
    confirmed: bool = False


class Component:
    AUTHENTICATION = 0x0001
    GAME_MANAGER = 0x0004
    REDIRECTOR = 0x0005
    STATS = 0x0007
    UTIL = 0x0009
    MESSAGING = 0x000F
    ASSOCIATION_LISTS = 0x0019
    GAME_REPORTING = 0x001C
    USER_SESSIONS = 0x7802


COMPONENT_NAMES = {v: k for k, v in vars(Component).items() if not k.startswith("_")}

_C = Component
KNOWN_COMMANDS = [
    # Util
    Cmd(_C.UTIL, 0x01, "fetchClientConfig", True),
    Cmd(_C.UTIL, 0x02, "ping", True),
    Cmd(_C.UTIL, 0x05, "util0x05", True),
    Cmd(_C.UTIL, 0x07, "preAuth", True),
    Cmd(_C.UTIL, 0x08, "postAuth", True),
    Cmd(_C.UTIL, 0x16, "setClientMetrics", True),
    # Authentication
    Cmd(_C.AUTHENTICATION, 0x0A, "login", True),
    Cmd(_C.AUTHENTICATION, 0x1D, "listEntitlements", True),
    Cmd(_C.AUTHENTICATION, 0x46, "getUserAccessToken", True),
    # UserSessions
    Cmd(_C.USER_SESSIONS, 0x08, "updateHardwareFlags", True),
    Cmd(_C.USER_SESSIONS, 0x0D, "lookupUsers", True),
    Cmd(_C.USER_SESSIONS, 0x14, "updateNetworkInfo", True),
    # Association lists
    Cmd(_C.ASSOCIATION_LISTS, 0x06, "getLists", True),
    # GameManager
    Cmd(_C.GAME_MANAGER, 0x02, "destroyGame", True),
    Cmd(_C.GAME_MANAGER, 0x03, "advanceGameState", True),
    Cmd(_C.GAME_MANAGER, 0x07, "setGameAttributes", True),
    Cmd(_C.GAME_MANAGER, 0x08, "setPlayerAttributes", True),
    Cmd(_C.GAME_MANAGER, 0x09, "joinGame", True),
    Cmd(_C.GAME_MANAGER, 0x0A, "createGameTemplate", True),
    Cmd(_C.GAME_MANAGER, 0x0B, "removePlayer", True),
    Cmd(_C.GAME_MANAGER, 0x0F, "finalizeGameCreation", True),
    Cmd(_C.GAME_MANAGER, 0x10, "startMatchmakingScenario", True),
    Cmd(_C.GAME_MANAGER, 0x11, "cancelMatchmakingScenario", True),
    Cmd(_C.GAME_MANAGER, 0x16, "leaveGameByGroup", True),
    Cmd(_C.GAME_MANAGER, 0x2D, "createOrJoinGame", True),
    Cmd(_C.GAME_MANAGER, 0x41, "meshEndpointsConnected", True),
    Cmd(_C.GAME_MANAGER, 0x42, "meshEndpointsDisconnected", True),
    Cmd(_C.GAME_MANAGER, 0x43, "meshEndpointsConnectionLost", True),
    Cmd(_C.GAME_MANAGER, 0x71, "getGameDataByUser", True),
    Cmd(_C.GAME_MANAGER, 0xAB, "telemetryReport", True),
]

_INDEX = {(c.component, c.command): c for c in KNOWN_COMMANDS}


def describe(component: int, command: int) -> str:
    c = _INDEX.get((component, command))
    comp = COMPONENT_NAMES.get(component, f"0x{component:04X}")
    if c:
        return f"{comp}.{c.name}" + ("" if c.confirmed else " (?)")
    return f"{comp}.0x{command:04X}"
