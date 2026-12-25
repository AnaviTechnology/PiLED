"""WLED JSON API emulation, as used by Home Assistant (python-wled).

AI-generated (OpenCode).

WLED differs from PiLED in that brightness is 0-255, effects and palettes are
numbers, segment ids start at 0 and "off" keeps the last brightness.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import uuid
import zlib

import psutil

from .effects import effect_metadata
from .models import OutputKind, Segment
from .palettes import BUILTIN_PALETTES

# Version reported to clients; python-wled rejects anything below 0.14.0.
WLED_VERSION = "0.15.0"
WLED_BUILD = 2412100

# The position is the WLED effect id, which presets and automations store:
# only ever append to this list.
EFFECT_ORDER = (
    "solid",
    "rainbow",
    "rainbow_cycle",
    "breathing",
    "fade",
    "blink",
    "strobe",
    "color_wipe",
    "scanner",
    "chase",
    "chase_1",
    "chase_1_rainbow",
    "chase_3_rainbow",
    "theatre_chase",
    "twinkle",
    "sparkle",
    "fire",
    "meteor",
    "comet",
    "running_lights",
    "gradient",
)


def effects() -> list[dict]:
    meta = {e["id"]: e for e in effect_metadata()}
    ordered = [meta.pop(i) for i in EFFECT_ORDER if i in meta]
    return ordered + list(meta.values())


def effect_names(engine) -> list[str]:
    """Names by WLED id. "RSVD" is WLED's placeholder for an unavailable
    effect, which keeps the ids of the others."""
    usable = {e["id"] for e in engine.effect_metadata()}
    return [e["name"] if e["id"] in usable else "RSVD" for e in effects()]


def _effect_count(engine) -> int:
    # clients fetch the effect list again when this changes
    return len(engine.effect_metadata())


def palette_entries(engine) -> list[tuple[str, str]]:
    entries = [(p.id, p.name) for p in BUILTIN_PALETTES]
    entries += [(p["id"], p["name"]) for p in engine.store.list_palettes()]
    return entries


def bri_out(pct) -> int:
    return max(0, min(255, round(int(pct) * 255 / 100)))


def bri_in(bri) -> int:
    bri = max(0, min(255, int(bri)))
    # never let a dim value round down to "off"
    return max(1, round(bri * 100 / 255)) if bri else 0


def _byte(v) -> int:
    return max(0, min(255, int(v)))


def _fx_out(effect_id: str) -> int:
    ids = [e["id"] for e in effects()]
    return ids.index(effect_id) if effect_id in ids else 0


def _fx_in(value) -> str | None:
    ids = [e["id"] for e in effects()]
    if isinstance(value, int) and 0 <= value < len(ids):
        return ids[value]
    return value if value in ids else None


def _pal_out(palette_id, entries) -> int:
    for i, (pid, _) in enumerate(entries):
        if pid == palette_id:
            return i
    return 0


def _color_in(value) -> list[int] | None:
    if isinstance(value, str):
        try:
            value = list(bytes.fromhex(value.lstrip("#")))
        except ValueError:
            return None
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        return None
    return [_byte(v) for v in value[:3]]


# --- segments ---------------------------------------------------------------

def _strips(engine) -> list:
    """Outputs shown to WLED clients: the addressable strips, or else the
    analog ones, each of which looks like a strip with a single LED."""
    runtimes = engine.outputs.list()
    addressable = [r for r in runtimes if r.config.kind == OutputKind.addressable]
    return sorted(addressable or runtimes, key=lambda r: r.config.start_index)


def _segment_slots(engine) -> list[tuple]:
    """(output, segment) pairs in WLED id order. The segment is None for an
    output without stored segments, which is shown as one full-length one."""
    slots = []
    for rt in _strips(engine):
        if not rt.segments:
            slots.append((rt, None))
        else:
            slots.extend((rt, s) for s in sorted(rt.segments, key=lambda s: s.start))
    return slots


def _full_segment(engine, rt) -> Segment:
    st = engine.state
    return Segment(
        id=1, name="All", start=0, stop=rt.config.length,
        colors=[list(st["color"]), [0, 0, 0], [0, 0, 0]],
        effect=st["effect"], speed=st["speed"], intensity=st["intensity"],
        palette=st["palette"],
    )


def _segment_out(engine, wid: int, rt, seg, palettes) -> dict:
    s = seg or _full_segment(engine, rt)
    start = rt.config.start_index + s.start
    stop = rt.config.start_index + s.stop
    out = {
        "id": wid,
        "start": start,
        "stop": stop,
        "len": stop - start,
        "grp": s.group,
        "spc": s.spacing,
        "of": 0,
        "on": s.on and s.brightness > 0,
        "frz": False,
        "bri": bri_out(s.brightness) or 255,
        "cct": 127,
        "col": s.clean_colors(),
        "fx": _fx_out(s.effect),
        "sx": s.speed,
        "ix": s.intensity,
        "pal": _pal_out(s.palette, palettes),
        "sel": wid == 0,
        "rev": s.reverse,
        "mi": False,
    }
    if s.name not in ("All", "Segment"):
        out["n"] = s.name
    return out


# --- documents --------------------------------------------------------------

def state(engine) -> dict:
    with engine.lock:
        palettes = palette_entries(engine)
        bri = engine.state["brightness"] or engine.last_brightness
        return {
            "on": engine.state["on"],
            "bri": bri_out(bri),
            "transition": 0,
            "ps": engine.current_preset,
            "pl": engine.player.playing,
            "nl": {"on": False, "dur": 60, "mode": 1, "tbri": 0, "rem": -1},
            "udpn": {"send": False, "recv": False, "sgrp": 0, "rgrp": 0},
            "lor": 0,
            "mainseg": 0,
            "seg": [
                _segment_out(engine, i, rt, seg, palettes)
                for i, (rt, seg) in enumerate(_segment_slots(engine))
            ],
        }


def info(engine, ws_clients: int = 0) -> dict:
    with engine.lock:
        runtimes = _strips(engine)
        count = max((r.config.start_index + r.config.length for r in runtimes), default=0)
        segments = len(_segment_slots(engine))
        presets = presets_document(engine)
        power = engine.power_info
        fps = round(engine.renderer.fps) if engine.renderer else 0
        max_psu = engine.power_settings.max_psu_ma
        palette_count = len(palette_entries(engine))
    disk = psutil.disk_usage(str(engine.settings.data_dir))
    return {
        "ver": WLED_VERSION,
        "vid": WLED_BUILD,
        "leds": {
            "count": count,
            "pwr": round(power.total_ma * power.multiplier),
            "fps": fps,
            "maxpwr": round(max_psu),
            "maxseg": 32,
            "lc": 1,
            "seglc": [1] * segments,
            "rgbw": False,
            "wv": False,
            "cct": False,
        },
        "str": False,
        "name": "PiLED",
        "udpport": 0,
        "live": False,
        "lm": "",
        "lip": "",
        "ws": ws_clients,
        "fxcount": _effect_count(engine),
        "palcount": palette_count,
        "cpalcount": 0,
        "fs": {
            "u": disk.used // 1024,
            "t": disk.total // 1024,
            # changes whenever the presets do, so clients fetch them again
            "pmt": zlib.crc32(json.dumps(presets, sort_keys=True).encode()) & 0x7FFFFFFF,
        },
        "ndc": -1,
        "arch": "linux",
        "freeheap": psutil.virtual_memory().available,
        "uptime": int(engine.diag.info()["uptime_s"]),
        "opt": 0,
        "brand": "PiLED",
        # not "WLED" and no repository: no firmware updates must be offered
        "product": "PiLED",
        "repo": "",
        "mac": mac_address(engine),
        "ip": next(iter(lan_addresses()), ""),
    }


def document(engine, ws_clients: int = 0) -> dict:
    return {
        "state": state(engine),
        "info": info(engine, ws_clients),
        "effects": effect_names(engine),
        "palettes": [name for _, name in palette_entries(engine)],
    }


def presets_document(engine) -> dict:
    palettes = palette_entries(engine)
    runtimes = {r.config.id: r for r in engine.outputs.list()}
    doc: dict[str, dict] = {"0": {}}
    for p in engine.presets.list():
        st = p["data"].get("state", {})
        segments = []
        for oid, od in (p["data"].get("outputs") or {}).items():
            if oid not in runtimes:
                continue
            for raw in od.get("segments") or []:
                segments.append(_segment_out(engine, len(segments), runtimes[oid], Segment(**raw), palettes))
        entry = {
            "n": p["name"],
            "on": bool(st.get("on", True)),
            "bri": bri_out(st.get("brightness", 100)),
            "seg": segments,
        }
        if p.get("quick"):
            entry["ql"] = p["quick"]
        doc[str(p["id"])] = entry
    known = {int(i) for i in doc}
    for p in engine.player.list():
        items = [i for i in p["items"] if i["preset"] in known]
        entry = {
            "n": p["name"],
            "playlist": {
                "ps": [i["preset"] for i in items],
                "dur": [round(i["duration"] * 10) for i in items],  # tenths of a second
                "transition": [0 for _ in items],
                "repeat": p["repeat"],
                "end": p["end"] or 0,
                "r": p["shuffle"],
            },
        }
        if p["quick"]:
            entry["ql"] = p["quick"]
        doc[str(p["id"])] = entry
    return doc


# --- state changes ----------------------------------------------------------

def apply(engine, body: dict) -> None:
    """Apply a WLED state object; unsupported keys are ignored."""
    with engine.lock:
        preset = body.get("ps")
        if isinstance(preset, int) and preset > 0:
            try:
                engine.presets.load(preset)
            except KeyError:
                pass
        if body.get("pl") == -1:
            engine.player.stop()
        if body.get("np"):
            engine.player.next()
        _apply_master(engine, body)
        segments = body.get("seg")
        if isinstance(segments, dict):
            # without an id, WLED changes all selected segments
            if "id" in segments:
                segments = [segments]
            else:
                segments = [{**segments, "id": i} for i in range(len(_segment_slots(engine)))]
        if isinstance(segments, list):
            # resolve ids first, as changes may add or remove segments
            slots = _segment_slots(engine)
            for position, patch in enumerate(segments):
                if isinstance(patch, dict):
                    _apply_segment(engine, slots, patch.get("id", position), patch)


def _apply_master(engine, body: dict) -> None:
    on = body.get("on")
    if on == "t":
        on = not engine.state["on"]
    bri = bri_in(body["bri"]) if isinstance(body.get("bri"), (int, float)) else None
    patch = {}
    if on is not None:
        patch["on"] = bool(on)
    if bri is not None and on is not False:
        patch["brightness"] = bri
    if patch:
        engine.apply_state(patch)
    if on is False and bri:
        engine.last_brightness = bri


def _segment_changes(engine, patch: dict, current: Segment) -> dict:
    changes: dict = {}
    colors = patch.get("col")
    if isinstance(colors, list):
        merged = current.clean_colors()
        for i, value in enumerate(colors[:3]):
            color = _color_in(value)
            if color:
                merged[i] = color
        if merged != current.clean_colors():
            changes["colors"] = merged
    if "fx" in patch:
        effect = _fx_in(patch["fx"])
        if effect:
            changes["effect"] = effect
    if isinstance(patch.get("sx"), int):
        changes["speed"] = _byte(patch["sx"])
    if isinstance(patch.get("ix"), int):
        changes["intensity"] = _byte(patch["ix"])
    if isinstance(patch.get("pal"), int):
        entries = palette_entries(engine)
        if 0 <= patch["pal"] < len(entries):
            # 0 is WLED's "default", i.e. no palette
            changes["palette"] = entries[patch["pal"]][0] if patch["pal"] else None
    if "on" in patch:
        changes["on"] = (not current.on) if patch["on"] == "t" else bool(patch["on"])
    if isinstance(patch.get("bri"), (int, float)):
        bri = bri_in(patch["bri"])
        if bri:
            changes["brightness"] = bri
        else:
            changes["on"] = False
    if "rev" in patch:
        changes["reverse"] = bool(patch["rev"])
    if isinstance(patch.get("grp"), int) and patch["grp"] >= 1:
        changes["group"] = patch["grp"]
    if isinstance(patch.get("spc"), int) and patch["spc"] >= 0:
        changes["spacing"] = patch["spc"]
    if isinstance(patch.get("n"), str):
        changes["name"] = patch["n"]
    return changes


def _apply_segment(engine, slots: list, wid, patch: dict) -> None:
    if not isinstance(wid, int) or wid < 0:
        return
    if wid >= len(slots):
        _add_segment(engine, patch)
        return
    rt, seg = slots[wid]
    current = seg or _full_segment(engine, rt)
    changes = _segment_changes(engine, patch, current)
    offset = rt.config.start_index
    for key in ("start", "stop"):
        if isinstance(patch.get(key), int):
            value = patch[key] - offset
            if value != getattr(current, key):
                changes[key] = value

    if patch.get("stop") == 0:
        if seg is not None:
            _set_segments(engine, rt, [s for s in rt.segments if s is not seg])
        return

    if rt.config.kind == OutputKind.analog:
        # analog outputs follow the global state and have no segments
        look = {k: changes[k] for k in ("effect", "speed", "intensity", "palette") if k in changes}
        if "colors" in changes:
            look["color"] = changes["colors"][0]
        if look:
            engine.apply_state(look)
        _apply_master(engine, {k: patch[k] for k in ("on", "bri") if k in patch})
        return

    # With a single segment its look is also the global one shown in the web UI
    if len(slots) == 1:
        look = {k: changes[k] for k in ("effect", "speed", "intensity", "palette") if k in changes}
        if "colors" in changes and changes["colors"][0] != current.clean_colors()[0]:
            look["color"] = changes["colors"][0]
        if look:
            engine.apply_state(look)
            current = seg = rt.segments[0] if rt.segments else None
            current = current or _full_segment(engine, rt)

    remaining = {k: v for k, v in changes.items() if getattr(current, k) != v}
    if not remaining:
        return
    updated = current.model_copy(update=remaining)
    others = [s for s in rt.segments if s is not seg]
    _set_segments(engine, rt, sorted(others + [updated], key=lambda s: s.start))
    engine.current_preset = -1


def _add_segment(engine, patch: dict) -> None:
    start, stop = patch.get("start"), patch.get("stop")
    if not isinstance(start, int) or not isinstance(stop, int) or stop <= start:
        return
    for rt in engine.outputs.list():
        offset = rt.config.start_index
        if rt.config.kind != OutputKind.addressable or not offset <= start < offset + rt.config.length:
            continue
        base = _full_segment(engine, rt)
        base = base.model_copy(update=_segment_changes(engine, patch, base))
        base.id = max((s.id for s in rt.segments), default=0) + 1
        base.name = patch.get("n") or "Segment"
        base.start, base.stop = start - offset, stop - offset
        _set_segments(engine, rt, sorted(rt.segments + [base], key=lambda s: s.start))
        return


def _set_segments(engine, rt, segments: list[Segment]) -> None:
    try:
        engine.outputs.set_segments(rt.config.id, segments)
    except ValueError as exc:
        engine.diag.error("wled", f"{rt.config.id}: {exc}")


# --- access and identity ----------------------------------------------------

def client_allowed(settings, host: str | None) -> bool:
    """Whether this client may use the WLED API without logging in."""
    if not settings.enabled:
        return False
    if not settings.allowed_ips:
        return True
    try:
        address = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    address = getattr(address, "ipv4_mapped", None) or address
    return any(address in ipaddress.ip_network(n, strict=False) for n in settings.allowed_ips)


def lan_addresses() -> list[str]:
    """IPv4 addresses of this host on real networks (no loopback or bridges)."""
    found = []
    for name, addresses in psutil.net_if_addrs().items():
        if name.startswith(("lo", "docker", "br-", "veth", "virbr")):
            continue
        for a in addresses:
            if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254.")):
                found.append(a.address)
    return found


def mac_address(engine) -> str:
    """Stable identity of this device (12 hex digits), picked once and stored
    so that switching network interface does not create a new device."""
    mac = engine.store.get_setting("wled_mac")
    if mac:
        return mac
    for name, addresses in sorted(psutil.net_if_addrs().items()):
        if name.startswith(("lo", "docker", "br-", "veth", "virbr")):
            continue
        for a in addresses:
            value = a.address.replace(":", "").lower()
            if a.family == psutil.AF_LINK and value.strip("0"):
                engine.store.set_setting("wled_mac", value)
                return value
    value = f"{uuid.getnode():012x}"
    engine.store.set_setting("wled_mac", value)
    return value
