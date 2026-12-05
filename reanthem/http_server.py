"""Server HTTP(S) generico: ogni istanza ospita una "app".

Un'app e' una funzione  app(req) -> (status, content_type, body_bytes)
dove `req` e' un HttpRequest. Ogni richiesta viene registrata nelle catture.

App disponibili:
  - redirector.app    : HTTPS su 42230, POST /redirector/getServerInstance
  - web_app (qui)     : /admin, servizi BIGS (/api, /token, /nucleus, /auth),
                        route statiche di data/http_routes.json, catch-all.
"""
from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import admin, bigs
from .web import App, HttpRequest, Response, json_response  # noqa: F401  (riesportati)

log = logging.getLogger("http")


def load_routes(path: str = "data/http_routes.json") -> dict:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def make_web_app(services) -> App:
    routes = load_routes()

    def app(req: HttpRequest) -> Response:
        if req.path == "/admin" or req.path.startswith("/admin/"):
            if not admin.authorized(services, req.client_ip, req.headers):
                return json_response(403, {"error": "accesso negato"})
            return admin.handle(services, req.method, req.path, req.body)

        resp = bigs.handle(services, req)
        if resp is not None:
            return resp

        route = routes.get(f"{req.method} {req.path}")
        if route:
            return json_response(route.get("status", 200), route.get("json", {}))
        log.warning("%s %s NON GESTITO (host=%s)", req.method, req.path, req.headers.get("Host"))
        return json_response(200, {})

    return app


def _make_handler(services, app: App, name: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ReAnthem/0.2"
        protocol_version = "HTTP/1.1"

        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            path, _, query = self.path.partition("?")
            req = HttpRequest(self.command, path, query, dict(self.headers), body, self.client_address[0])
            try:
                status, ctype, payload = app(req)
            except Exception:
                log.exception("[%s] errore su %s %s", name, self.command, path)
                status, ctype, payload = json_response(500, {"error": "errore interno"})
            services.capture.http({
                "server": name, "method": self.command, "path": self.path,
                "host": self.headers.get("Host"), "headers": dict(self.headers),
                "body": body.decode("utf-8", "replace")[:20000], "status": status,
                "matched": status != 404 and payload != b"{}",
            })
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _serve

        def log_message(self, fmt, *args):
            pass

    return Handler


class HttpServer:
    def __init__(self, services, host: str, port: int, app: App | None = None,
                 ssl_ctx=None, name: str = "http"):
        app = app or make_web_app(services)
        self.httpd = ThreadingHTTPServer((host, port), _make_handler(services, app, name))
        if ssl_ctx is not None:
            self.httpd.socket = ssl_ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.name, self.host, self.port = name, host, self.httpd.server_address[1]
        self.tls = ssl_ctx is not None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        log.info("[%s] in ascolto su %s:%d (%s)", self.name, self.host, self.port,
                 "HTTPS" if self.tls else "HTTP")

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
