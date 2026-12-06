"""Server TCP Blaze (usato sia per il redirector sia per il server principale)."""
from __future__ import annotations

import asyncio
import logging
import ssl

from .blaze import handlers  # noqa: F401  (registra gli handler)
from .blaze.packet import Framing, Packet, get_framing
from .blaze.router import Session, dispatch

log = logging.getLogger("blaze.server")


def make_ssl_context(cert: str, key: str) -> ssl.SSLContext | None:
    if not cert:
        return None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # I client Blaze piu' vecchi negoziano TLS datati: si abbassa il minimo.
    ctx.minimum_version = ssl.TLSVersion.TLSv1
    try:
        ctx.set_ciphers("ALL:@SECLEVEL=0")
    except ssl.SSLError:
        pass
    ctx.load_cert_chain(cert, key)
    return ctx


class BlazeServer:
    def __init__(self, name: str, services, host: str, port: int,
                 framing: str, ssl_ctx: ssl.SSLContext | None = None):
        self.name = name
        self.services = services
        self.host, self.port = host, port
        self.framing_name = framing
        self.ssl_ctx = ssl_ctx
        self._server: asyncio.base_events.Server | None = None

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, self.host, self.port, ssl=self.ssl_ctx)
        log.info("[%s] in ascolto su %s:%d (%s, framing=%s)", self.name, self.host, self.port,
                 "TLS" if self.ssl_ctx else "chiaro", self.framing_name)

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = "%s:%s" % writer.get_extra_info("peername")[:2]
        framing: Framing = get_framing(self.framing_name)
        capture = self.services.capture
        session = Session(peer=peer, services=self.services)

        async def send(p: Packet) -> None:
            capture.packet("out", peer, p)
            writer.write(framing.build(p))
            await writer.drain()

        async def notify(p: Packet) -> None:
            p.msg_id = 0          # le notifiche Fire2 usano msg_num 0 (anthem-serv)
            await send(p)

        session.send_notification = notify
        log.info("[%s] connessione da %s", self.name, peer)
        buf = bytearray()
        try:
            while True:
                chunk = await reader.read(65536)
                if not chunk:
                    break
                buf += chunk
                while True:
                    try:
                        pkt, used = framing.try_parse(bytes(buf))
                    except Exception as e:
                        capture.raw("in", peer, bytes(buf), f"framing error: {e}")
                        log.error("[%s] framing non valido da %s: %s (dati salvati)", self.name, peer, e)
                        return
                    if pkt is None:
                        break
                    del buf[:used]
                    capture.packet("in", peer, pkt)
                    resp = await dispatch(session, pkt)
                    if resp is not None:
                        await send(resp)
                    pending, session.after_reply = session.after_reply, []
                    for notification in pending:
                        await notify(notification)
        except (ConnectionResetError, asyncio.IncompleteReadError, ssl.SSLError) as e:
            log.info("[%s] %s disconnesso: %s", self.name, peer, e)
        finally:
            if buf:
                capture.raw("in", peer, bytes(buf), "dati residui alla chiusura")
            writer.close()
            log.info("[%s] chiusa %s", self.name, peer)
