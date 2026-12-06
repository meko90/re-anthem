"""Client di prova: simula la sequenza iniziale del client Anthem.

  python tools/test_client.py [host]

1. POST XML al redirector (HTTP o HTTPS secondo config: con TLS il certificato
   self-signed viene accettato senza verifica, SOLO per questo strumento)
2. preAuth, login, listEntitlements, fetchClientConfig sul server Blaze
3. GET dei personaggi sul servizio BIGS
"""
from __future__ import annotations

import json
import re
import socket
import ssl
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reanthem.blaze import tdf  # noqa: E402
from reanthem.blaze.components import Component, describe  # noqa: E402
from reanthem.blaze.packet import MsgType, Packet, get_framing  # noqa: E402
from reanthem.config import Config  # noqa: E402


def insecure_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def call(sock, framing, msg_id, comp, cmd, body: tdf.TdfStruct):
    sock.sendall(framing.build(Packet(comp, cmd, msg_id=msg_id, payload=tdf.encode(body))))
    buf = b""
    while True:
        pkt, used = framing.try_parse(buf)
        if pkt and pkt.msg_type == MsgType.NOTIFICATION:
            print(f"<- notifica {describe(pkt.component, pkt.command)}")
            buf = buf[used:]
            continue
        if pkt:
            print(f"<- {describe(pkt.component, pkt.command)} err=0x{pkt.error:X}")
            decoded = tdf.decode(pkt.payload)
            print(json.dumps(decoded.to_python(), indent=2, default=str))
            return decoded
        chunk = sock.recv(65536)
        if not chunk:
            raise ConnectionError("connessione chiusa")
        buf += chunk


def main() -> None:
    cfg = Config.load()
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    tls = bool(cfg.tls_cert)
    scheme = "https" if tls else "http"

    xml = b"<serverinstancerequest><name>anthem-1-pc</name><clientversion>test</clientversion></serverinstancerequest>"
    req = urllib.request.Request(f"{scheme}://{host}:{cfg.redirector_port}/redirector/getServerInstance",
                                 data=xml, method="POST")
    with urllib.request.urlopen(req, context=insecure_ctx() if tls else None) as r:
        answer = r.read().decode()
    print("<- redirector:", answer)
    bhost = re.search(r"<hostname>(.*?)</hostname>", answer).group(1)
    bport = int(re.search(r"<port>(\d+)</port>", answer).group(1))

    framing = get_framing(cfg.framing)
    # con TLS l'hostname annunciato e' quello del certificato: ci colleghiamo a
    # `host` ma verifichiamo il nome annunciato, come farebbe il gioco
    raw = socket.create_connection((host if tls else bhost, bport))
    s = insecure_ctx().wrap_socket(raw, server_hostname=cfg.redirector_hostname) if tls else raw
    with s:
        call(s, framing, 1, Component.UTIL, 0x07, tdf.TdfStruct())
        login = call(s, framing, 2, Component.AUTHENTICATION, 0x0A, tdf.TdfStruct().str("AUTH", "test-client"))
        call(s, framing, 3, Component.AUTHENTICATION, 0x1D, tdf.TdfStruct())
        call(s, framing, 4, Component.UTIL, 0x01, tdf.TdfStruct().str("CFID", "AnthemMainConfig"))
    pid = login.get("SESS").get("UID")

    with urllib.request.urlopen(f"{cfg.bigs_url}/api/character/{pid}/characters") as r:
        print("<- BIGS personaggi:", r.read().decode())


if __name__ == "__main__":
    main()
