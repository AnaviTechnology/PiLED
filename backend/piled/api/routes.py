from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .auth import current_user, require_admin
from fastapi.responses import JSONResponse

from ..models import (
    DEFAULT_ANALOG_GPIOS,
    DEFAULT_LED_COUNT,
    DEFAULT_PLAYLIST_SECONDS,
    OutputConfig,
    Palette,
    Playlist,
    PowerSettings,
    Segment,
    WledSettings,
)
from ..palettes import BUILTIN_PALETTES, builtin_palette_ids

router = APIRouter(prefix="/api")


def eng(request: Request):
    return request.app.state.engine


@router.get("/state")
def get_state(request: Request, _: dict = Depends(current_user)):
    return eng(request).snapshot()


@router.post("/state")
def post_state(request: Request, patch: dict, _: dict = Depends(current_user)):
    allowed = {"on", "brightness", "color", "white", "kelvin", "effect", "speed", "intensity", "palette"}
    clean = {k: v for k, v in patch.items() if k in allowed}
    if not clean:
        raise HTTPException(400, "no valid state keys")
    if "brightness" in clean:
        clean["brightness"] = max(0, min(100, int(clean["brightness"])))  # 0-100 %
    eng(request).apply_state(clean)
    return eng(request).snapshot()


@router.get("/outputs")
def list_outputs(request: Request, _: dict = Depends(current_user)):
    e = eng(request)
    return {"outputs": e.snapshot()["outputs"], "address_space": e.outputs.address_space()}


@router.post("/outputs")
def create_output(request: Request, body: dict, _: dict = Depends(require_admin)):
    try:
        cfg = OutputConfig(**body)
    except Exception as exc:
        raise HTTPException(422, f"invalid output config: {exc}")
    try:
        rt = eng(request).outputs.add(cfg)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    eng(request).check_effect()
    return rt.config.model_dump(mode="json")


@router.put("/outputs/{output_id}")
def update_output(request: Request, output_id: str, body: dict, _: dict = Depends(require_admin)):
    body = {**body, "id": output_id}
    try:
        cfg = OutputConfig(**body)
    except Exception as exc:
        raise HTTPException(422, f"invalid output config: {exc}")
    try:
        rt = eng(request).outputs.update(cfg)
    except KeyError:
        raise HTTPException(404, f"unknown output '{output_id}'")
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    eng(request).check_effect()
    return rt.config.model_dump(mode="json")


@router.delete("/outputs/{output_id}")
def delete_output(request: Request, output_id: str, _: dict = Depends(require_admin)):
    try:
        eng(request).outputs.remove(output_id)
    except KeyError:
        raise HTTPException(404, f"unknown output '{output_id}'")
    return {"deleted": output_id}


@router.post("/outputs/{output_id}/enable")
def set_enabled(request: Request, output_id: str, body: dict, _: dict = Depends(require_admin)):
    eng(request).outputs.set_enabled(output_id, bool(body.get("enabled", True)))
    return eng(request).outputs.get(output_id).config.model_dump(mode="json")


@router.post("/outputs/{output_id}/brightness")
def set_output_brightness(request: Request, output_id: str, body: dict, _: dict = Depends(require_admin)):
    eng(request).outputs.set_brightness(output_id, int(body.get("brightness", 255)))
    return eng(request).outputs.get(output_id).config.model_dump(mode="json")


@router.get("/outputs/{output_id}/segments")
def get_segments(request: Request, output_id: str, _: dict = Depends(current_user)):
    try:
        segs = eng(request).outputs.get_segments(output_id)
    except KeyError:
        raise HTTPException(404, f"unknown output '{output_id}'")
    return {"segments": [s.model_dump(mode="json") for s in segs]}


@router.put("/outputs/{output_id}/segments")
def put_segments(request: Request, output_id: str, body: dict, _: dict = Depends(require_admin)):
    try:
        segs = [Segment(**s) for s in body.get("segments", [])]
        eng(request).outputs.set_segments(output_id, segs)
    except KeyError:
        raise HTTPException(404, f"unknown output '{output_id}'")
    except Exception as exc:
        raise HTTPException(422, str(exc))
    return {"segments": [s.model_dump(mode="json") for s in segs]}


@router.post("/outputs/{output_id}/segments")
def add_segment(request: Request, output_id: str, body: dict, _: dict = Depends(require_admin)):
    try:
        seg = Segment(**body)
        segs = eng(request).outputs.get_segments(output_id)
        seg.id = max([s.id for s in segs], default=0) + 1  # ids are 1-based for users
        segs.append(seg)
        eng(request).outputs.set_segments(output_id, segs)
    except KeyError:
        raise HTTPException(404, f"unknown output '{output_id}'")
    except Exception as exc:
        raise HTTPException(422, str(exc))
    return seg.model_dump(mode="json")


@router.delete("/outputs/{output_id}/segments/{segment_id}")
def delete_segment(request: Request, output_id: str, segment_id: int, _: dict = Depends(require_admin)):
    segs = eng(request).outputs.get_segments(output_id)
    segs = [s for s in segs if s.id != segment_id]
    eng(request).outputs.set_segments(output_id, segs)
    return {"deleted": segment_id}


@router.get("/effects")
def list_effects(request: Request, _: dict = Depends(current_user)):
    return {"effects": eng(request).effect_metadata()}


@router.get("/palettes")
def list_palettes(request: Request, _: dict = Depends(current_user)):
    custom = eng(request).store.list_palettes()
    return {"palettes": [p.model_dump(mode="json") for p in BUILTIN_PALETTES] + custom}


@router.post("/palettes")
def create_palette(request: Request, body: dict, _: dict = Depends(require_admin)):
    try:
        pal = Palette(**body)
    except Exception as exc:
        raise HTTPException(422, str(exc))
    if pal.id in builtin_palette_ids():
        raise HTTPException(409, "cannot override a built-in palette id")
    eng(request).store.upsert_palette(pal.model_dump(mode="json"))
    return pal.model_dump(mode="json")


@router.delete("/palettes/{palette_id}")
def delete_palette(request: Request, palette_id: str, _: dict = Depends(require_admin)):
    if palette_id in builtin_palette_ids():
        raise HTTPException(409, "cannot delete a built-in palette")
    eng(request).store.delete_palette(palette_id)
    return {"deleted": palette_id}


@router.get("/power")
def get_power(request: Request, _: dict = Depends(current_user)):
    e = eng(request)
    return {"settings": e.power_settings.model_dump(mode="json"), "current": e.power_info.to_dict()}


@router.put("/power/settings")
def put_power_settings(request: Request, body: dict, _: dict = Depends(require_admin)):
    try:
        ps = PowerSettings(**body)
    except Exception as exc:
        raise HTTPException(422, str(exc))
    eng(request).set_power_settings(ps)
    return ps.model_dump(mode="json")


@router.get("/wled/settings")
def get_wled_settings(request: Request, _: dict = Depends(current_user)):
    return eng(request).wled_settings.model_dump(mode="json")


@router.put("/wled/settings")
def put_wled_settings(request: Request, body: dict, _: dict = Depends(require_admin)):
    try:
        ws = WledSettings(**body)
    except Exception as exc:
        raise HTTPException(422, str(exc))
    eng(request).set_wled_settings(ws)
    return ws.model_dump(mode="json")


@router.get("/hardware/pwm")
def pwm_hardware(_: dict = Depends(current_user)):
    import os
    from pathlib import Path as _P

    base = _P("/sys/class/pwm")
    chips = []
    if base.is_dir():
        for chip_dir in sorted(base.glob("pwmchip*")):
            try:
                chip = int(chip_dir.name.replace("pwmchip", ""))
            except ValueError:
                continue
            channels = sorted(
                int(d.name.replace("pwm", ""))
                for d in chip_dir.glob("pwm*")
                if d.name.replace("pwm", "").isdigit()
            )
            chips.append({"chip": chip, "channels": channels})
    # Pi 5: RP1 PWM block has one channel per GPIO 12/13/18/19.
    gpio_map = []
    if chips:
        chip = chips[0]["chip"]
        for i, gpio in enumerate([12, 13, 18, 19]):
            gpio_map.append({"gpio": gpio, "chip": chip, "channel": i})
    return {
        "default_gpios": list(DEFAULT_ANALOG_GPIOS),
        "default_led_count": DEFAULT_LED_COUNT,
        "available": bool(chips),
        "chips": chips,
        "gpio_map": gpio_map,
        "note": "Pi 5 RP1 PWM: GPIO 12/13/18/19 -> channels 0-3; on other boards use the listed chips/channels",
    }


@router.get("/info")
def get_info(request: Request, _: dict = Depends(current_user)):
    e = eng(request)
    return e.diag.info({
        "fps": round(e.renderer.fps, 1) if e.renderer else 0.0,
        "outputs": len(e.outputs.list()),
        "renderer_running": e.renderer is not None,
        "simulated": e.settings.simulate,
    })


@router.get("/presets")
def list_presets(request: Request, _: dict = Depends(current_user)):
    return {"presets": eng(request).presets.list()}


@router.post("/presets")
def save_preset(request: Request, body: dict, _: dict = Depends(require_admin)):
    pid = eng(request).presets.save(
        name=str(body.get("name", "Preset")),
        quick=str(body.get("quick", "")),
        preset_id=body.get("id"),
    )
    return eng(request).presets.get(pid)


@router.get("/presets/{preset_id}")
def get_preset(request: Request, preset_id: int, _: dict = Depends(current_user)):
    p = eng(request).presets.get(preset_id)
    if p is None:
        raise HTTPException(404, "unknown preset")
    return p


@router.delete("/presets/{preset_id}")
def delete_preset(request: Request, preset_id: int, _: dict = Depends(require_admin)):
    eng(request).presets.delete(preset_id)
    return {"deleted": preset_id}


@router.post("/presets/{preset_id}/load")
def load_preset(request: Request, preset_id: int, _: dict = Depends(current_user)):
    try:
        return eng(request).presets.load(preset_id)
    except KeyError:
        raise HTTPException(404, "unknown preset")


@router.get("/playlists")
def list_playlists(request: Request, _: dict = Depends(current_user)):
    player = eng(request).player
    return {
        "playlists": player.list(),
        "playing": player.playing,
        "default_duration": DEFAULT_PLAYLIST_SECONDS,
    }


def _save_playlist(request: Request, body: dict, playlist_id: int | None) -> dict:
    try:
        saved = eng(request).player.save(Playlist(**body), playlist_id)
    except KeyError:
        raise HTTPException(404, "unknown playlist")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"id": saved}


@router.post("/playlists")
def create_playlist(request: Request, body: dict, _: dict = Depends(require_admin)):
    return _save_playlist(request, body, None)


@router.put("/playlists/{playlist_id}")
def update_playlist(request: Request, playlist_id: int, body: dict, _: dict = Depends(require_admin)):
    return _save_playlist(request, body, playlist_id)


@router.post("/playlists/stop")
def stop_playlist(request: Request, _: dict = Depends(current_user)):
    eng(request).player.stop()
    return {"playing": -1}


@router.post("/playlists/next")
def next_playlist_entry(request: Request, _: dict = Depends(current_user)):
    eng(request).player.next()
    return {"playing": eng(request).player.playing}


@router.get("/backup")
def get_backup(request: Request, _: dict = Depends(require_admin)):
    return JSONResponse(eng(request).store.export_all())


@router.post("/backup/restore")
def restore_backup(request: Request, body: dict, _: dict = Depends(require_admin)):
    e = eng(request)
    try:
        e.store.import_all(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    e.outputs.shutdown_all()
    e.outputs.load_all()
    return {"restored": True, "outputs": len(e.outputs.list())}
