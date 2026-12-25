from __future__ import annotations

import threading

import numpy as np

from . import __version__
from .config import Settings
from .diagnostics import Diagnostics
from .effects import effect_metadata
from .models import OutputKind, PowerSettings, WledSettings
from .outputs import OutputManager
from .playlists import PlaylistPlayer
from .power import LimitResult, PowerLimiter
from .presets import PresetManager
from .renderer import Renderer
from .store import Store

_STATE_KEYS = ("on", "brightness", "color", "white", "kelvin", "effect", "speed", "intensity", "palette")


class Engine:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.ensure_dirs()
        self.store = Store(settings.db_path)
        self.lock = threading.RLock()
        self.diag = Diagnostics()
        self.outputs = OutputManager(self.store, settings.simulate)
        self._closed = False
        self._load_settings()
        self.limiter = PowerLimiter(self.power_settings)
        self.power_info = LimitResult.empty(self.power_settings)
        self.state: dict = {
            "on": True,
            "brightness": 100,  # 0-100 % (100% == 255)
            "color": [0, 128, 0],
            "white": 0,
            "kelvin": 4000,
            "effect": "solid",
            "speed": 128,
            "intensity": 128,
            "palette": None,
        }
        # last non-zero brightness, restored when turning the output back ON
        self.last_brightness: int = 100
        self.presets = PresetManager(self)
        self.player = PlaylistPlayer(self)
        # preset last loaded and not modified since, -1 if none (WLED "ps")
        self.current_preset: int = -1
        self.renderer: Renderer | None = None

    def _load_settings(self) -> None:
        ps = self.store.get_setting("power")
        self.power_settings = PowerSettings(**(ps or {}))
        if hasattr(self, "limiter"):
            self.limiter.update_settings(self.power_settings)
        self.wled_settings = WledSettings(**(self.store.get_setting("wled") or {}))
        auth = self.store.get_setting("auth") or {}
        self.auth_settings = {"enabled": bool(auth.get("enabled", True))}

    def start(self) -> None:
        with self.lock:
            if self._closed:
                self.store = Store(self.settings.db_path)
                self.outputs.store = self.store
                self._load_settings()
                self._closed = False
            self.outputs.load_all()
            if self.settings.enable_renderer:
                self.renderer = Renderer(self)
                self.renderer.start()

    def analog_only(self) -> bool:
        outputs = self.outputs.list()
        return bool(outputs) and all(rt.config.kind == OutputKind.analog for rt in outputs)

    def effect_metadata(self) -> list[dict]:
        """The effects that make sense on the configured outputs."""
        analog = self.analog_only()
        return [e for e in effect_metadata() if e["analog"] or not analog]

    def check_effect(self) -> None:
        """Fall back to solid if the effect does not suit the outputs."""
        with self.lock:
            if self.state["effect"] not in {e["id"] for e in self.effect_metadata()}:
                self.state["effect"] = "solid"

    def stop(self) -> None:
        if self.renderer is not None:
            self.renderer.stop()
            self.renderer = None
        self.outputs.shutdown_all()
        self.store.close()
        self._closed = True

    def set_auth_enabled(self, enabled: bool) -> None:
        with self.lock:
            self.auth_settings["enabled"] = bool(enabled)
            self.store.set_setting("auth", {"enabled": bool(enabled)})

    def set_power_settings(self, ps: PowerSettings) -> None:
        with self.lock:
            self.power_settings = ps
            self.limiter.update_settings(ps)
            self.store.set_setting("power", ps.model_dump(mode="json"))

    def set_wled_settings(self, ws: WledSettings) -> None:
        with self.lock:
            self.wled_settings = ws
            self.store.set_setting("wled", ws.model_dump(mode="json"))

    def _apply_on_brightness(self, patch: dict) -> None:
        """Keep `on` and `brightness` in sync: brightness 0% <=> OFF.

        - pressing OFF remembers the current brightness and sets brightness to 0%
        - pressing ON restores the remembered brightness
        - setting the slider to 0% switches OFF; any value > 0% switches ON
        """
        st = self.state
        bri = max(0, min(100, int(st.get("brightness", 100))))
        if "on" in patch and not patch["on"]:
            if bri > 0:
                self.last_brightness = bri
            bri = 0
        elif "on" in patch and patch["on"] and bri == 0:
            bri = self.last_brightness
        if "brightness" in patch:
            new = max(0, min(100, int(patch["brightness"])))  # 0-100 % (100% == 255)
            if new > 0:
                self.last_brightness = new
            elif bri > 0:
                self.last_brightness = bri
            bri = new
        st["brightness"] = bri
        st["on"] = bri > 0

    def apply_state(self, patch: dict) -> None:
        with self.lock:
            self.current_preset = -1
            self._apply_on_brightness(patch)
            if not self.state["on"]:
                self.player.stop()  # or the next entry would switch on again
            for key in _STATE_KEYS:
                if key in patch and key not in ("on", "brightness"):
                    self.state[key] = patch[key]
            self.check_effect()
            col = None
            if isinstance(patch.get("color"), (list, tuple)) and len(patch["color"]) >= 3:
                col = [max(0, min(255, int(v))) for v in patch["color"][:3]]
            for rt in self.outputs.list():
                if not rt.segments:
                    continue
                changed = False
                for seg in rt.segments:
                    if col is not None:
                        seg.colors[0] = col
                        changed = True
                    for k in ("effect", "speed", "intensity", "palette"):
                        if k in patch:
                            setattr(seg, k, patch[k])
                            changed = True
                if changed:
                    self.store.set_segments(
                        rt.config.id, [s.model_dump(mode="json") for s in rt.segments]
                    )

    def snapshot(self) -> dict:
        with self.lock:
            outs = []
            for rt in self.outputs.list():
                st = rt.driver.status()
                cap = rt.driver.capabilities()
                outs.append({
                    "id": rt.config.id,
                    "name": rt.config.name,
                    "kind": rt.config.kind.value,
                    "enabled": rt.config.enabled,
                    "brightness": rt.config.brightness,
                    "start_index": rt.config.start_index,
                    "length": rt.config.length,
                    "channels": rt.config.channel_count,
                    "config": rt.config.model_dump(mode="json"),
                    "segments": [s.model_dump(mode="json") for s in rt.segments],
                    "driver": {
                        "ok": st.ok,
                        "error": st.error,
                        "fps": round(st.fps, 1),
                        "detail": st.detail,
                        "hardware": cap.hardware,
                        "protocol": cap.protocol,
                    },
                })
            return {
                "on": self.state["on"],
                "brightness": self.state["brightness"],
                "color": self.state["color"],
                "white": self.state["white"],
                "kelvin": self.state["kelvin"],
                "effect": self.state["effect"],
                "speed": self.state["speed"],
                "intensity": self.state["intensity"],
                "palette": self.state["palette"],
                "playlist": self.player.playing,
                "outputs": outs,
                "power": self.power_info.to_dict(),
                "address_space": self.outputs.address_space(),
                "fps": round(self.renderer.fps, 1) if self.renderer else 0.0,
                "version": __version__,
            }

    def preview(self) -> dict:
        with self.lock:
            frames = dict(self.renderer.frames) if self.renderer else {}
            out: dict[str, dict] = {}
            for rt in self.outputs.list():
                f = frames.get(rt.config.id)
                if f is None:
                    continue
                if rt.config.kind == OutputKind.addressable:
                    n = f.shape[0]
                    px = f[np.linspace(0, n - 1, min(n, 150)).astype(int)] if n > 150 else f
                    out[rt.config.id] = {
                        "kind": "addressable",
                        "pixels": px.tolist(),
                        "segments": [[s.start, s.stop] for s in rt.segments],
                    }
                else:
                    out[rt.config.id] = {"kind": "analog", "channels": f.tolist()}
            return out
