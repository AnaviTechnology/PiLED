from __future__ import annotations

import asyncio
import logging

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import Settings
from ..engine import Engine
from . import auth, routes, wled
from .websocket import broadcast_loop, ws_endpoint

log = logging.getLogger("piled.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = Engine(settings)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine.start()
        task = asyncio.create_task(broadcast_loop(app))
        log.info("PiLED %s started (data dir: %s)", __version__, settings.data_dir)
        try:
            yield
        finally:
            task.cancel()
            engine.stop()
            log.info("PiLED stopped (LEDs safely off)")

    app = FastAPI(title="PiLED", version=__version__, lifespan=lifespan)
    app.state.engine = engine

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    app.include_router(auth.router)
    app.include_router(routes.router)
    app.include_router(wled.router)
    app.websocket("/ws")(ws_endpoint)

    static = settings.static_dir
    if static.is_dir():
        app.mount("/", StaticFiles(directory=str(static), html=True), name="static")
    return app
