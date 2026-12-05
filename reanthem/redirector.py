"""Redirector di Anthem: HTTPS + XML.

Il client contatta `spring18.gosredirector.ea.com:42230` e chiede, con un
POST XML, l'indirizzo del server Blaze. Il formato e' quello documentato in
docs/PROTOCOLLO_ANTHEM.md (fonte: anthem-serv, testato col client reale).
"""
from __future__ import annotations

import ipaddress
import logging
import re
import socket
from xml.sax.saxutils import escape

from .web import HttpRequest, Response

log = logging.getLogger("redirector")

REDIRECTOR_PATH = "/redirector/getServerInstance"


def _tag(xml: str, name: str) -> str:
    m = re.search(rf"<{name}>(.*?)</{name}>", xml, re.S | re.I)
    return m.group(1).strip() if m else ""


def _ip_as_int(host: str) -> int:
    try:
        return int(ipaddress.IPv4Address(host))
    except ValueError:
        return int(ipaddress.IPv4Address(socket.gethostbyname(host)))


def render_server_instance(host: str, port: int, secure: bool) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<serverinstanceinfo>"
        '<address member="0"><valu>'
        f"<hostname>{escape(host)}</hostname>"
        f"<ip>{_ip_as_int(host)}</ip>"
        f"<port>{int(port)}</port>"
        "</valu></address>"
        f"<secure>{1 if secure else 0}</secure>"
        "<trialservicename></trialservicename>"
        "<defaultdnsaddress>0</defaultdnsaddress>"
        "</serverinstanceinfo>"
    )


def make_app(services):
    def app(req: HttpRequest) -> Response:
        if req.method != "POST" or req.path != REDIRECTOR_PATH:
            return 404, "text/plain", b""
        xml = req.body.decode("utf-8", "replace")
        client = {k: _tag(xml, k) for k in ("name", "clientversion", "connectionprofile")}
        log.info("getServerInstance da %s: %s", req.client_ip, client)
        cfg = services.config
        body = render_server_instance(cfg.public_host, cfg.blaze_port, bool(cfg.tls_cert))
        return 200, "application/xml", body.encode()

    return app
