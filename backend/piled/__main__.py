from __future__ import annotations

import logging
import socket

import uvicorn

from .api.app import create_app
from .config import Settings

log = logging.getLogger("piled")


def bind(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    return sock


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = Settings()
    app = create_app(settings)
    sockets = [bind(settings.host, settings.port)]
    # WLED clients (Home Assistant) only speak to port 80 (AI-generated)
    if settings.wled_port == settings.port:
        app.state.wled_port = settings.port
    elif settings.wled_port:
        try:
            sockets.append(bind(settings.host, settings.wled_port))
            app.state.wled_port = settings.wled_port
        except OSError as exc:
            log.warning("cannot listen on port %s, Home Assistant will not work: %s", settings.wled_port, exc)
    server = uvicorn.Server(uvicorn.Config(app, log_level=settings.log_level))
    server.run(sockets=sockets)


if __name__ == "__main__":
    main()
