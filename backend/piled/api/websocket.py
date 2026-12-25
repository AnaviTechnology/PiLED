from __future__ import annotations

import asyncio
import json
import logging
import threading
import time

from fastapi import WebSocket, WebSocketDisconnect

from .. import wled

log = logging.getLogger("piled.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()
        self.lock = threading.Lock()
        # WLED clients (Home Assistant) get WLED-format messages (AI-generated)
        self.wled: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        with self.lock:
            self.active.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        with self.lock:
            self.active.discard(ws)
            self.wled.discard(ws)

    def wled_count(self) -> int:
        return len(self.wled)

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


def _logged_in(ws: WebSocket) -> bool:
    from .auth import COOKIE_NAME, token_hash

    eng = ws.app.state.engine
    token = ws.cookies.get(COOKIE_NAME)
    if not token:
        parts = ws.headers.get("authorization", "").split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]
    sess = eng.store.get_session(token_hash(token)) if token else None
    usr = eng.store.get_user(sess["username"]) if sess else None
    return bool(usr and usr["enabled"])


def _wled_message(eng) -> dict:
    return {"state": wled.state(eng), "info": wled.info(eng, manager.wled_count())}


async def _serve_wled(ws: WebSocket) -> None:
    eng = ws.app.state.engine
    await ws.accept()
    manager.wled.add(ws)
    try:
        await ws.send_json(_wled_message(eng))
        while True:
            try:
                msg = json.loads(await ws.receive_text())
            except ValueError:
                continue
            if isinstance(msg, dict):
                wled.apply(eng, msg)
                await ws.send_json(_wled_message(eng))
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.warning("WLED websocket failed: %s", exc)
    finally:
        manager.disconnect(ws)


async def ws_endpoint(ws: WebSocket) -> None:
    eng = ws.app.state.engine
    logged_in = _logged_in(ws)
    # The web UI says who it is; anything else without a login is a WLED client
    if (
        not logged_in
        and ws.query_params.get("client") != "piled"
        and wled.client_allowed(eng.wled_settings, ws.client.host if ws.client else None)
    ):
        await _serve_wled(ws)
        return
    if eng.auth_settings.get("enabled", True) and not logged_in:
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


async def _broadcast_wled(eng, last: dict) -> None:
    """Push to WLED clients on change, and every 30 s to refresh the info."""
    for ws in list(manager.wled):
        if not wled.client_allowed(eng.wled_settings, ws.client.host if ws.client else None):
            manager.disconnect(ws)
            await ws.close(code=4401)
    if not manager.wled:
        return
    state = wled.state(eng)
    now = time.monotonic()
    if state == last.get("state") and now - last.get("sent", 0.0) < 30.0:
        return
    last.update(state=state, sent=now)
    message = {"state": state, "info": wled.info(eng, manager.wled_count())}
    for ws in list(manager.wled):
        try:
            await ws.send_json(message)
        except Exception:
            manager.disconnect(ws)


async def broadcast_loop(app, interval: float = 0.25) -> None:
    eng = app.state.engine
    last_wled: dict = {}
    while True:
        try:
            await manager.broadcast({
                "type": "state",
                "state": eng.snapshot(),
                "preview": eng.preview(),
            })
            await _broadcast_wled(eng, last_wled)
            eng.player.tick()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("broadcast failed: %s", exc)
        await asyncio.sleep(interval)
