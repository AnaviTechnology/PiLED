"""HTTP routes of the WLED API emulation (see piled/wled.py).

AI-generated (OpenCode).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import wled
from .auth import current_user
from .websocket import manager


def wled_access(request: Request) -> None:
    """WLED clients cannot log in, so allow them if the WLED API is enabled;
    otherwise require a login like the rest of the API."""
    e = request.app.state.engine
    if not wled.client_allowed(e.wled_settings, request.client.host if request.client else None):
        current_user(request)


router = APIRouter(dependencies=[Depends(wled_access)])


def eng(request: Request):
    return request.app.state.engine


@router.get("/json")
@router.get("/json/", include_in_schema=False)
def get_all(request: Request):
    return wled.document(eng(request), manager.wled_count())


@router.get("/json/si")
def get_state_info(request: Request):
    e = eng(request)
    return {"state": wled.state(e), "info": wled.info(e, manager.wled_count())}


@router.get("/json/state")
def get_state(request: Request):
    return wled.state(eng(request))


@router.post("/json")
@router.post("/json/state")
def post_state(request: Request, body: dict):
    e = eng(request)
    wled.apply(e, body)
    return wled.state(e)


@router.get("/json/info")
def get_info(request: Request):
    return wled.info(eng(request), manager.wled_count())


@router.get("/json/effects")
def get_effects(request: Request):
    return wled.effect_names(eng(request))


@router.get("/json/fxdata")
def get_fxdata(request: Request):
    return ["" for _ in wled.effect_names(eng(request))]


@router.get("/json/palettes")
def get_palettes(request: Request):
    return [name for _, name in wled.palette_entries(eng(request))]


@router.get("/json/cfg")
def get_cfg():
    return {}


@router.get("/presets.json")
def get_presets(request: Request):
    return wled.presets_document(eng(request))


@router.get("/reset")
def reset():
    # WLED reboots here; PiLED deliberately does nothing.
    return {"success": True}
