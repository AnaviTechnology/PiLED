from __future__ import annotations

import numpy as np

from ..palettes import PaletteSampler
from .base import Effect, EffectMeta, set_color


def hsv_to_rgb_array(h: np.ndarray, s: float, v: float) -> np.ndarray:
    h6 = np.mod(h, 1.0) * 6.0
    i = np.floor(h6).astype(int) % 6
    f = h6 - np.floor(h6)
    p = v * (1 - s)
    q = v * (1 - f * s)
    t = v * (1 - (1 - f) * s)
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1) * 255.0


def _white_extract(buf: np.ndarray) -> None:
    if buf.shape[1] > 3:
        buf[:, 3] = np.minimum(buf[:, 0], np.minimum(buf[:, 1], buf[:, 2]))


class Solid(Effect):
    meta = EffectMeta("solid", "Solid", "Single solid colour", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        set_color(buf, colors[0])


class Rainbow(Effect):
    meta = EffectMeta("rainbow", "Rainbow", "Moving rainbow across the strip", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        h = (np.arange(n) / max(n - 1, 1) + t * self.rate(speed) * 0.2) % 1.0
        buf[:, 0:3] = hsv_to_rgb_array(h, 1.0, 1.0)
        _white_extract(buf)


class RainbowCycle(Effect):
    meta = EffectMeta("rainbow_cycle", "Rainbow Cycle", "Whole strip cycles through hues", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        h = np.full(n, (t * self.rate(speed) * 0.2) % 1.0)
        buf[:, 0:3] = hsv_to_rgb_array(h, 1.0, 1.0)
        _white_extract(buf)


class Breathing(Effect):
    meta = EffectMeta("breathing", "Breathing", "Smooth brightness pulse", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        b = 0.5 + 0.5 * np.sin(2 * np.pi * t * self.rate(speed) * 0.5)
        set_color(buf, [c * b for c in colors[0]])


class Fade(Effect):
    meta = EffectMeta("fade", "Fade", "Smooth transition between two colours", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        ph = (t * self.rate(speed) * 0.3) % 2.0
        k = ph if ph < 1.0 else 2.0 - ph
        c1, c2 = colors[0], colors[1] if len(colors) > 1 else colors[0]
        set_color(buf, [c1[i] * (1 - k) + c2[i] * k for i in range(3)])


class Blink(Effect):
    meta = EffectMeta("blink", "Blink", "On/off blinking", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        on = (t * self.rate(speed)) % 1.0 < 0.5
        set_color(buf, colors[0] if on else [0, 0, 0])


class Strobe(Effect):
    meta = EffectMeta("strobe", "Strobe", "Fast brightness pulses", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        on = (t * self.rate(speed) * 2.0) % 1.0 < 0.1
        set_color(buf, colors[0] if on else [0, 0, 0])


class ColorWipe(Effect):
    meta = EffectMeta("color_wipe", "Colour Wipe", "Wipe between two colours")

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        ph = (t * self.rate(speed) * 0.5) % 2.0
        p = ph if ph < 1.0 else 2.0 - ph
        pos = int(p * n)
        c2 = colors[1] if len(colors) > 1 else [0, 0, 0]
        buf[:] = c2
        buf[:pos] = colors[0]
        _white_extract(buf)


class Scanner(Effect):
    meta = EffectMeta("scanner", "Scanner", "KITT-style moving light")

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        ph = (t * self.rate(speed)) % 2.0
        p = ph if ph < 1.0 else 2.0 - ph
        c = int(p * max(n - 1, 1))
        w = max(1, n // 30)
        buf[:] = 0
        lo, hi = max(0, c - w), min(n, c + w + 1)
        buf[lo:hi] = colors[0]
        _white_extract(buf)


class _ChaseBase(Effect):
    width = 3
    rainbow = False

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        c2 = np.array(colors[1] if len(colors) > 1 else [0, 0, 0], dtype=np.float32) * 0.2
        buf[:] = c2
        pos = int((t * self.rate(speed) * n) % n)
        for k in range(self.width):
            idx = (pos + k) % n
            if self.rainbow:
                # hue follows the Rainbow effect: by position + time
                h = ((pos + k) / max(n - 1, 1) + t * self.rate(speed) * 0.2) % 1.0
                buf[idx, 0:3] = hsv_to_rgb_array(np.array([h]), 1.0, 1.0)[0]
            else:
                buf[idx] = colors[0]
        _white_extract(buf)


class Chase(_ChaseBase):
    # id "chase" kept for backwards compatibility with stored segments/presets
    meta = EffectMeta("chase", "Chase 3", "Three-pixel chase")
    width = 3


class Chase1(_ChaseBase):
    meta = EffectMeta("chase_1", "Chase 1", "Single-pixel chase")
    width = 1


class Chase1Rainbow(_ChaseBase):
    meta = EffectMeta("chase_1_rainbow", "Chase 1 Rainbow", "Single-pixel chase, rainbow colour")
    width = 1
    rainbow = True


class Chase3Rainbow(_ChaseBase):
    meta = EffectMeta("chase_3_rainbow", "Chase 3 Rainbow", "Three-pixel chase, rainbow colours")
    width = 3
    rainbow = True


class TheatreChase(Effect):
    meta = EffectMeta("theatre_chase", "Theatre Chase", "Every third pixel chases")

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        q = int(t * self.rate(speed) * 3.0) % 3
        buf[:] = 0
        buf[q::3] = colors[0]
        _white_extract(buf)


class Twinkle(Effect):
    meta = EffectMeta("twinkle", "Twinkle", "Random fading pixels")

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        tw = self._state_for(n)
        tw *= 0.85
        spawn = np.random.random(n) < (intensity / 255.0) * 0.3
        tw[spawn] = 1.0
        c1 = np.array(colors[0], dtype=np.float32)
        c2 = np.array(colors[1] if len(colors) > 1 else [0, 0, 0], dtype=np.float32) * 0.1
        buf[:] = tw[:, None] * c1 + (1 - tw)[:, None] * c2
        _white_extract(buf)


class Sparkle(Effect):
    meta = EffectMeta("sparkle", "Sparkle", "Random bright sparkles")

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        c2 = np.array(colors[1] if len(colors) > 1 else [0, 0, 0], dtype=np.float32) * 0.1
        buf[:] = c2
        k = max(1, int(n * (intensity / 255.0) * 0.05))
        idx = np.random.choice(n, min(k, n), replace=False)
        buf[idx] = colors[0]
        _white_extract(buf)


class Fire(Effect):
    meta = EffectMeta("fire", "Fire", "Flame simulation")

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        heat = self._state_for(n)
        cool = np.random.uniform(0, 0.05 + (intensity / 255.0) * 0.4, n)
        heat[1:] = np.clip(heat[:-1] - cool[1:], 0, 1)
        heat[0] = min(1.0, heat[0] + (intensity / 255.0) * 0.2)
        if palette is not None:
            buf[:, 0:3] = palette.sample_array(1.0 - heat)
        else:
            c1 = np.array(colors[0], dtype=np.float32)
            stops = np.array([[0, 0, 0], [80, 10, 0], [200, 60, 0], [255, 200, 60]], dtype=np.float32)
            x = (1.0 - heat) * 3.0
            i = np.clip(x.astype(int), 0, 2)
            f = (x - i)[:, None]
            buf[:, 0:3] = stops[i] * (1 - f) + stops[i + 1] * f
        _white_extract(buf)


class _CometBase(Effect):
    trail = 10

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        trail = max(2, int(self.trail * (0.5 + intensity / 255.0)))
        span = n + trail
        pos = (t * self.rate(speed) * span * 0.5) % span - trail
        idx = np.arange(n)
        dist = pos - idx
        lit = (dist >= 0) & (dist <= trail)
        fade = np.where(lit, (1.0 - dist / trail) ** 2, 0.0)
        c1 = np.array(colors[0], dtype=np.float32)
        c2 = np.array(colors[1] if len(colors) > 1 else [0, 0, 0], dtype=np.float32) * 0.05
        buf[:] = c2 + fade[:, None] * (c1 - c2)
        _white_extract(buf)


class Meteor(_CometBase):
    meta = EffectMeta("meteor", "Meteor", "Comet with fading trail")
    trail = 12


class Comet(_CometBase):
    meta = EffectMeta("comet", "Comet", "Comet with short trail")
    trail = 6


class RunningLights(Effect):
    meta = EffectMeta("running_lights", "Running Lights", "Sine-wave brightness", analog=True)

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        w = 0.5 + 0.5 * np.sin(2 * np.pi * (np.arange(n) / max(n - 1, 1) * 3 - t * self.rate(speed)))
        c1 = np.array(colors[0], dtype=np.float32)
        buf[:] = w[:, None] * c1
        _white_extract(buf)


class Gradient(Effect):
    meta = EffectMeta(
        "gradient", "Gradient", "Scrolling colour gradient from palette or two colours",
        supports_palette=True, analog=True,
    )

    def render(self, buf, t, speed, intensity, colors, palette):
        n = buf.shape[0]
        x = (np.arange(n) / max(n - 1, 1) + t * self.rate(speed) * 0.1) % 1.0
        if palette is not None:
            buf[:, 0:3] = palette.sample_array(x)
        else:
            c1 = np.array(colors[0], dtype=np.float32)
            c2 = np.array(colors[1] if len(colors) > 1 else [255, 255, 255], dtype=np.float32)
            buf[:, 0:3] = c1[None, :] * (1 - x[:, None]) + c2[None, :] * x[:, None]
        _white_extract(buf)


ALL_EFFECT_CLASSES = [
    Solid, Rainbow, RainbowCycle, Breathing, Fade, Blink, Strobe, ColorWipe, Scanner,
    Chase, Chase1, Chase1Rainbow, Chase3Rainbow, TheatreChase, Twinkle, Sparkle, Fire,
    Meteor, Comet, RunningLights, Gradient,
]
