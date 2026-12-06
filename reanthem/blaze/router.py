"""Smistamento dei pacchetti Blaze verso gli handler.

Per aggiungere un comando:

    from reanthem.blaze.router import handler
    from reanthem.blaze.components import Component

    @handler(Component.UTIL, 0x02)
    async def ping(ctx, req):
        return TdfStruct().int("STIM", int(time.time()))

Un handler riceve il contesto di sessione e la richiesta decodificata
(TdfStruct) e restituisce un TdfStruct (risposta), `None` (risposta vuota)
oppure solleva BlazeError(codice) per una risposta di errore.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from . import tdf
from .components import describe
from .packet import MsgType, Packet

log = logging.getLogger("blaze.router")

Handler = Callable[["Session", tdf.TdfStruct], Awaitable["tdf.TdfStruct | None"]]
_HANDLERS: dict[tuple[int, int], Handler] = {}


class BlazeError(Exception):
    def __init__(self, code: int, msg: str = ""):
        super().__init__(msg or f"blaze error 0x{code:X}")
        self.code = code


@dataclass
class Session:
    """Stato di una connessione client."""
    peer: str
    services: Any                     # oggetto con .config, .db, .capture
    account_id: int | None = None
    persona_id: int | None = None
    persona_name: str | None = None
    data: dict = field(default_factory=dict)
    # invia subito una notifica (quindi PRIMA della risposta al comando in corso)
    send_notification: Callable[[Packet], Awaitable[None]] | None = None
    # notifiche da inviare DOPO la risposta al comando in corso
    after_reply: list = field(default_factory=list)

    async def notify(self, component: int, command: int, body) -> None:
        """Notifica immediata (prima della risposta). `body` e' un TdfStruct."""
        from . import tdf
        if self.send_notification:
            await self.send_notification(Packet(component, command, MsgType.NOTIFICATION, 0,
                                                payload=tdf.encode(body)))

    def notify_after(self, component: int, command: int, body) -> None:
        """Notifica da inviare subito dopo la risposta."""
        from . import tdf
        self.after_reply.append(Packet(component, command, MsgType.NOTIFICATION, 0,
                                       payload=tdf.encode(body)))


def handler(component: int, command: int):
    def deco(fn: Handler) -> Handler:
        key = (component, command)
        if key in _HANDLERS:
            raise RuntimeError(f"handler duplicato per {describe(*key)}")
        _HANDLERS[key] = fn
        return fn
    return deco


def register_acks(component: int, *commands: int) -> None:
    """Registra comandi a cui basta una risposta vuota (conferma)."""
    async def ack(session, req):
        return None
    for cmd in commands:
        handler(component, cmd)(ack)


def registered() -> list[tuple[int, int]]:
    return sorted(_HANDLERS)


async def dispatch(session: Session, req: Packet) -> Packet | None:
    if req.msg_type == MsgType.PING:
        return req.ping_reply()
    if req.msg_type != MsgType.REQUEST:
        log.debug("ignoro pacchetto non-richiesta %s", describe(req.component, req.command))
        return None

    fn = _HANDLERS.get((req.component, req.command))
    name = describe(req.component, req.command)
    if fn is None:
        # Strategia di ricerca: rispondere vuoto e registrare. Molti client
        # tollerano risposte vuote e proseguono, rivelando il comando successivo.
        log.warning("NON GESTITO %s (%d byte) da %s", name, len(req.payload), session.peer)
        return req.reply(b"")

    try:
        body = tdf.decode(req.payload) if req.payload else tdf.TdfStruct()
    except tdf.TdfError as e:
        log.error("payload non decodificabile per %s: %s", name, e)
        body = tdf.TdfStruct()

    try:
        resp = await fn(session, body)
    except BlazeError as e:
        log.info("%s -> errore 0x%X", name, e.code)
        return req.reply(b"", error=e.code)
    except Exception:
        log.exception("eccezione nell'handler %s", name)
        return req.reply(b"", error=0x0001)

    log.info("%s gestito", name)
    return req.reply(tdf.encode(resp) if resp is not None else b"")
