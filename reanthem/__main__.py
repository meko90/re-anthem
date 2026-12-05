"""Avvio: python -m reanthem [--config config.json]"""
from __future__ import annotations

import argparse
import asyncio
import logging
from dataclasses import dataclass, field

from .blaze.components import describe
from .blaze.router import registered
from .blaze_server import BlazeServer, make_ssl_context
from .capture import CaptureLog
from .config import Config
from .db import Database
from .http_server import HttpServer
from .profile import ProfileService
from .redirector import make_app as redirector_app


@dataclass
class Services:
    config: Config
    db: Database
    capture: CaptureLog
    profiles: ProfileService = None  # type: ignore[assignment]
    # ultimo personaggio che ha fatto login da un certo IP: collega la sessione
    # Blaze alle richieste HTTP BIGS finche' non sappiamo come il client si
    # identifica (token) su BIGS.
    last_login_by_ip: dict = field(default_factory=dict)
    # file di configurazione su cui il pannello salva le modifiche ("" = non salvare)
    config_path: str = ""

    def __post_init__(self):
        if self.profiles is None:
            self.profiles = ProfileService(self.db)


async def run(cfg: Config, config_path: str = "config.json") -> None:
    services = Services(cfg, Database(cfg.database), CaptureLog(cfg.capture_dir), config_path=config_path)
    ssl_ctx = make_ssl_context(cfg.tls_cert, cfg.tls_key)
    log = logging.getLogger("main")
    log.info("%s - handler Blaze: %s", cfg.server_name, ", ".join(describe(*k) for k in registered()))
    log.info("mod attivi: %s", ", ".join(cfg.mods) or "nessuno")
    log.info("catture in %s", services.capture.path)
    if not ssl_ctx:
        log.warning("TLS disattivato: il client Anthem originale richiede TLS su redirector e Blaze")

    redirector = HttpServer(services, cfg.bind_host, cfg.redirector_port,
                            app=redirector_app(services), ssl_ctx=ssl_ctx, name="redirector")
    blaze = BlazeServer("blaze", services, cfg.bind_host, cfg.blaze_port, cfg.framing, ssl_ctx)
    web = HttpServer(services, cfg.bind_host, cfg.http_port, name="bigs+admin")

    redirector.start()
    await blaze.start()
    web.start()
    log.info("file hosts: 127.0.0.1  %s", cfg.redirector_hostname)
    log.info("pannello: http://127.0.0.1:%d/admin", cfg.http_port)
    try:
        await asyncio.Event().wait()
    finally:
        web.stop()
        await blaze.stop()
        redirector.stop()


def main() -> None:
    ap = argparse.ArgumentParser(description="Re-Anthem - server privato sperimentale")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--write-default-config", action="store_true",
                    help="scrive config.json con i valori di default ed esce")
    args = ap.parse_args()

    cfg = Config.load(args.config)
    if args.write_default_config:
        cfg.save(args.config)
        print(f"Scritto {args.config}")
        return
    logging.basicConfig(level=cfg.log_level,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    try:
        asyncio.run(run(cfg, args.config))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
