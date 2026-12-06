from __future__ import annotations

import asyncio
import json
import logging
import threading

from fastapi import WebSocket, WebSocketDisconnect

log = logging.getLogger("piled.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()
        self.lock = threading.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        with self.lock:
            self.active.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        with self.lock:
            self.active.discard(ws)

    async def broadcast(self, msg: dict) -> None:
        text = json.dumps(msg)
        with self.lock:
            targets = list(self.active)
        for ws in targets:
            try:
                await ws.send_text(text)
            except Exception:
                self.disconnect(ws)


manager = ConnectionManager()


async def ws_endpoint(ws: WebSocket) -> None:
    eng = ws.app.state.engine
    if eng.auth_settings.get("enabled", True):
        from .auth import COOKIE_NAME, token_hash

        token = ws.cookies.get(COOKIE_NAME)
        if not token:
            parts = ws.headers.get("authorization", "").split()
            if len(parts) == 2 and parts[0].lower() == "bearer":
                token = parts[1]
        sess = eng.store.get_session(token_hash(token)) if token else None
        usr = eng.store.get_user(sess["username"]) if sess else None
        if not usr or not usr["enabled"]:
            await ws.close(code=4401)
            return
    await manager.connect(ws)
    try:
        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
            except Exception:
                continue
            if msg.get("cmd") == "state" and isinstance(msg.get("patch"), dict):
                ws.app.state.engine.apply_state(msg["patch"])
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:
        manager.disconnect(ws)


async def broadcast_loop(app, interval: float = 0.25) -> None:
    eng = app.state.engine
    while True:
        try:
            await manager.broadcast({
                "type": "state",
                "state": eng.snapshot(),
                "preview": eng.preview(),
            })
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("broadcast failed: %s", exc)
        await asyncio.sleep(interval)
