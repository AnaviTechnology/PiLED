from __future__ import annotations

import threading

import numpy as np

from . import __version__
from .config import Settings
from .diagnostics import Diagnostics
from .models import OutputKind, PowerSettings
from .outputs import OutputManager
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
            "brightness": 255,
            "color": [0, 128, 0],
            "white": 0,
            "kelvin": 4000,
            "effect": "solid",
            "speed": 128,
            "intensity": 128,
            "palette": None,
        }
        self.presets = PresetManager(self)
        self.renderer: Renderer | None = None

    def _load_settings(self) -> None:
        ps = self.store.get_setting("power")
        self.power_settings = PowerSettings(**(ps or {}))
        if hasattr(self, "limiter"):
            self.limiter.update_settings(self.power_settings)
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

    def apply_state(self, patch: dict) -> None:
        with self.lock:
            for key in _STATE_KEYS:
                if key in patch:
                    self.state[key] = patch[key]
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
