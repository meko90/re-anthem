"""GameManager (0x0004) - FASE INIZIALE.

Qui solo i comandi che non richiedono di gestire sessioni di gioco.
Matchmaking, Fort Tarsis/missioni (createGameTemplate, startMatchmakingScenario,
joinGame...) richiedono notifiche GameSetup complesse: sono il prossimo
grande blocco di lavoro, da costruire sulle nostre catture.
"""
from __future__ import annotations

from ..components import Component
from ..router import handler, register_acks
from ..tdf import TdfList, TdfStruct, TdfType

PROTOCOL_VERSION = "17000"   # confermato


@handler(Component.GAME_MANAGER, 0x71)
async def get_game_data_by_user(session, req):
    return TdfStruct().list("GDAT", TdfList(TdfType.STRUCT, []))


register_acks(Component.GAME_MANAGER, 0xAB)
