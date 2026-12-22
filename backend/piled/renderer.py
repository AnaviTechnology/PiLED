from __future__ import annotations

import threading
import time

import numpy as np

from .color import kelvin_to_cct_channels, rgb_to_kelvin
from .drivers.simulated import SimulatedDriver
from .effects import get_effect_or_default
from .models import CHANNEL_NAMES, AnalogConfig, OutputKind, Segment
from .palettes import PaletteSampler, get_builtin_palette


def color_to_channels(rgb: np.ndarray, cfg: AnalogConfig, kelvin: float, white: int) -> np.ndarray:
    r, g, b = float(rgb[0]), float(rgb[1]), float(rgb[2])
    order = cfg.channel_order.upper()
    if len(order) == 3 and all(c in order for c in "RGB"):
        perm = [order.index(c) for c in "RGB"]
        r, g, b = float(rgb[perm[0]]), float(rgb[perm[1]]), float(rgb[perm[2]])
    names = CHANNEL_NAMES[cfg.channel_type.value]
    w = float(white) if white > 0 else min(r, g, b)
    k = float(kelvin) if kelvin else rgb_to_kelvin(int(r), int(g), int(b))
    ww, cw = kelvin_to_cct_channels(k)
    lut = {"r": r, "g": g, "b": b, "w": w, "ww": float(ww), "cw": float(cw)}
    return np.array([lut[n] for n in names], dtype=np.float32)


class Renderer(threading.Thread):
    def __init__(self, engine):
        super().__init__(name="piled-renderer", daemon=True)
        self.engine = engine
        self._stop_event = threading.Event()
        self.fps = 0.0
        self.frames: dict[str, np.ndarray] = {}
        self.t = 0.0
        self._palette_cache: dict[str, PaletteSampler] = {}

    def _palette(self, pid) -> PaletteSampler | None:
        if not pid:
            return None
        if pid in self._palette_cache:
            return self._palette_cache[pid]
        pal = get_builtin_palette(pid)
        if pal is None:
            data = self.engine.store.list_palettes()
            for p in data:
                if p["id"] == pid:
                    pal = type("P", (), {"colors": p["colors"]})()
                    break
        if pal is None:
            return None
        sampler = PaletteSampler(pal.colors)
        self._palette_cache[pid] = sampler
        return sampler

    def _implicit_segment(self, n: int) -> Segment:
        st = self.engine.state
        return Segment(
            id=0, name="All", start=0, stop=n,
            colors=[list(st.get("color", [0, 128, 0])), [0, 0, 0], [0, 0, 0]],
            effect=st.get("effect", "solid"),
            speed=st.get("speed", 128), intensity=st.get("intensity", 128),
            palette=st.get("palette"),
        )

    def run(self) -> None:
        eng = self.engine
        frame_time = 1.0 / max(1, eng.settings.fps)
        last = time.monotonic()
        while not self._stop_event.is_set():
            t0 = time.monotonic()
            self.t = t0
            try:
                self.render_frame()
            except Exception as exc:
                eng.diag.error("renderer", repr(exc))
            now = time.monotonic()
            dt = now - last
            if dt > 0:
                inst = 1.0 / dt
                self.fps = inst if self.fps == 0 else 0.9 * self.fps + 0.1 * inst
            last = now
            delay = frame_time - (now - t0)
            if delay > 0:
                self._stop_event.wait(delay)

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=5.0)

    def _render_addressable(self, rt, on: bool, master: float) -> np.ndarray:
        eng = self.engine
        cfg = rt.config
        acfg = cfg.addressable
        n, ch = cfg.length, cfg.channel_count
        buf = np.zeros((n, ch), dtype=np.float32)
        if on and cfg.enabled:
            segs = rt.segments or [self._implicit_segment(n)]
            for seg in segs:
                if not seg.on:
                    continue
                # defensive: never write outside the current buffer (e.g. right
                # after the LED count changed)
                start = min(seg.start, n)
                stop = min(seg.stop, n)
                if start >= stop:
                    continue
                tmp = np.zeros((stop - start, ch), dtype=np.float32)
                eff = get_effect_or_default(seg.effect)
                eff.render(tmp, self.t, seg.speed, seg.intensity, seg.clean_colors(),
                           self._palette(seg.palette or eng.state.get("palette")))
                tmp *= seg.brightness / 100.0  # segment brightness is 0-100 %
                if seg.reverse:
                    tmp = tmp[::-1]
                buf[start:stop] = tmp
            buf *= master * (cfg.brightness / 100.0) * (acfg.max_brightness / 100.0)
        return buf

    def _render_analog(self, rt, on: bool, master: float) -> np.ndarray:
        eng = self.engine
        cfg = rt.config
        acfg = cfg.analog
        ch = cfg.channel_count
        if not (on and cfg.enabled):
            return np.zeros(ch, dtype=np.float32)
        eff = get_effect_or_default(eng.state.get("effect", "solid"))
        if not eff.meta.analog:
            eff = get_effect_or_default("solid")
        rgb = np.zeros((1, 3), dtype=np.float32)
        colors = [list(eng.state.get("color", [0, 128, 0])), [0, 0, 0], [0, 0, 0]]
        eff.render(rgb, self.t, eng.state.get("speed", 128), eng.state.get("intensity", 128),
                   colors, self._palette(eng.state.get("palette")))
        vals = color_to_channels(rgb[0], acfg, eng.state.get("kelvin", 4000), eng.state.get("white", 0))
        return vals * master * (cfg.brightness / 100.0)

    def render_frame(self) -> None:
        eng = self.engine
        with eng.lock:
            on = bool(eng.state.get("on", True))
            master = eng.state.get("brightness", 100) / 100.0  # master brightness is 0-100 %
            items = []
            for rt in eng.outputs.list():
                if rt.config.kind == OutputKind.addressable:
                    buf = self._render_addressable(rt, on, master)
                else:
                    buf = self._render_analog(rt, on, master)
                items.append((rt, buf))
            lim = eng.limiter.compute([(rt.config, buf) for rt, buf in items])
            eng.power_info = lim
            mult_by_id = {o.output_id: o.multiplier for o in lim.outputs}
            for rt, buf in items:
                final = np.clip(buf * mult_by_id.get(rt.config.id, 1.0), 0, 255).astype(np.uint8)
                try:
                    rt.driver.write(final)
                except Exception as exc:
                    eng.diag.error("driver", f"{rt.config.id}: {exc}")
                self.frames[rt.config.id] = final
                if isinstance(rt.driver, SimulatedDriver):
                    rt.driver.set_fps(self.fps)
