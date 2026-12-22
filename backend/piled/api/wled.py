from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .auth import current_user

from ..effects import effect_metadata
from ..palettes import BUILTIN_PALETTES

router = APIRouter()


def eng(request: Request):
    return request.app.state.engine


def _bri_out(pct) -> int:
    """Internal brightness 0-100 % -> WLED wire format 0-255 (100% == 255)."""
    return max(0, min(255, round(int(pct) * 255 / 100)))


def _bri_in(bri) -> int:
    """WLED wire brightness 0-255 -> internal 0-100 %."""
    return max(0, min(100, round(int(bri) * 100 / 255)))


def _wled_segments(snap: dict) -> list[dict]:
    segs = []
    sid = 0
    for o in snap["outputs"]:
        if o["kind"] != "addressable":
            continue
        base = o["start_index"]
        stored = o["segments"]
        if not stored:
            stored = [{
                "id": 0, "start": 0, "stop": o["length"], "on": True, "brightness": o.get("brightness", 100),
                "colors": [snap["color"], [0, 0, 0], [0, 0, 0]], "effect": snap["effect"],
                "speed": snap["speed"], "intensity": snap["intensity"], "palette": snap["palette"],
                "reverse": False, "group": 1, "spacing": 0, "name": "All",
            }]
        for s in stored:
            segs.append({
                "id": sid,
                "start": base + s["start"],
                "stop": base + s["stop"],
                "grp": s.get("group", 1),
                "spc": s.get("spacing", 0),
                "rev": bool(s.get("reverse", False)),
                "bri": _bri_out(s.get("brightness", 100)),
                "on": bool(s.get("on", True)),
                "col": [list(c) for c in s.get("colors", [[255, 255, 255]])][:3],
                "fx": s.get("effect", "solid"),
                "sx": s.get("speed", 128),
                "ix": s.get("intensity", 128),
                "pal": s.get("palette") or 0,
            })
            sid += 1
    return segs


@router.get("/json/state")
def wled_get_state(request: Request, _: dict = Depends(current_user)):
    snap = eng(request).snapshot()
    total_leds = sum(o["length"] for o in snap["outputs"] if o["kind"] == "addressable")
    return {
        "on": snap["on"],
        "bri": _bri_out(snap["brightness"]),
        "col": [list(snap["color"])],
        "seg": _wled_segments(snap),
        "fx": snap["effect"],
        "sx": snap["speed"],
        "ix": snap["intensity"],
        "pal": snap["palette"] or 0,
        "leds": {"count": total_leds, "pwr": snap["power"]["estimated_ma"]},
    }


@router.post("/json/state")
def wled_post_state(request: Request, body: dict, _: dict = Depends(current_user)):
    e = eng(request)
    patch = {}
    if "on" in body:
        patch["on"] = bool(body["on"])
    if "bri" in body:
        patch["brightness"] = _bri_in(body["bri"])  # WLED 0-255 -> internal 0-100 %
    if "col" in body and body["col"]:
        c = body["col"][0]
        patch["color"] = [max(0, min(255, int(v))) for v in (list(c) + [0, 0, 0])[:3]]
    if "fx" in body:
        patch["effect"] = str(body["fx"])
    if "sx" in body:
        patch["speed"] = int(body["sx"])
    if "ix" in body:
        patch["intensity"] = int(body["ix"])
    if "pal" in body:
        patch["palette"] = body["pal"] if isinstance(body["pal"], str) else None
    if patch:
        e.apply_state(patch)
    for seg_patch in body.get("seg") or []:
        if not isinstance(seg_patch, dict):
            continue
        _apply_wled_segment(e, seg_patch)
    return wled_get_state(request)


def _apply_wled_segment(e, sp: dict) -> None:
    from ..models import Segment

    start = int(sp.get("start", 0))
    stop = int(sp.get("stop", 0))
    for rt in e.outputs.list():
        if rt.config.kind.value != "addressable":
            continue
        base = rt.config.start_index
        for seg in rt.segments:
            if base + seg.start == start and base + seg.stop == stop:
                if "col" in sp and sp["col"]:
                    c = sp["col"][0]
                    seg.colors[0] = [max(0, min(255, int(v))) for v in (list(c) + [0, 0, 0])[:3]]
                if "bri" in sp:
                    seg.brightness = _bri_in(sp["bri"])
                if "fx" in sp:
                    seg.effect = str(sp["fx"])
                if "sx" in sp:
                    seg.speed = int(sp["sx"])
                if "ix" in sp:
                    seg.intensity = int(sp["ix"])
                e.store.set_segments(rt.config.id, [s.model_dump(mode="json") for s in rt.segments])
                return


@router.get("/json/info")
def wled_info(request: Request, _: dict = Depends(current_user)):
    e = eng(request)
    snap = e.snapshot()
    total_leds = sum(o["length"] for o in snap["outputs"] if o["kind"] == "addressable")
    info = e.diag.info({"fps": snap["fps"]})
    return {
        "ver": snap["version"],
        "cn": "PiLED",
        "vid": 1,
        "leds": {
            "count": total_leds,
            "pwr": snap["power"]["estimated_ma"],
            "maxpwr": snap["power"]["max_ma"],
            "lim": snap["power"]["active"],
        },
        "str": False,
        "ndc": len(snap["outputs"]),
        "uptime": info["uptime_s"],
        "cpu": info["cpu_percent"],
        "mem": info["memory"].get("percent"),
        "fs": {"u": 0, "t": 0},
    }


@router.get("/json/effects")
def wled_effects(_: dict = Depends(current_user)):
    return [{"id": e["id"], "name": e["name"]} for e in effect_metadata()]


@router.get("/json/palettes")
def wled_palettes(request: Request, _: dict = Depends(current_user)):
    pals = [{"id": p.id, "name": p.name} for p in BUILTIN_PALETTES]
    pals += [{"id": p["id"], "name": p["name"]} for p in eng(request).store.list_palettes()]
    return pals


@router.get("/json/cfg")
def wled_cfg(request: Request, _: dict = Depends(current_user)):
    snap = eng(request).snapshot()
    return {
        "led": {
            "count": sum(o["length"] for o in snap["outputs"] if o["kind"] == "addressable"),
            "maxpwr": snap["power"]["max_ma"],
            "lum": _bri_out(snap["brightness"]),
        },
        "out": [{"id": o["id"], "name": o["name"], "kind": o["kind"]} for o in snap["outputs"]],
    }
