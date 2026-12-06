from __future__ import annotations

import colorsys
import math


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def clamp8(v: float) -> int:
    return 0 if v < 0 else 255 if v > 255 else int(round(v))


def rgb_to_hsv(r: int, g: int, b: int) -> tuple[float, float, float]:
    h, s, v = colorsys.rgb_to_hsv(clamp(r, 0, 255) / 255, clamp(g, 0, 255) / 255, clamp(b, 0, 255) / 255)
    return h * 360.0, s * 100.0, v * 100.0


def hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((h % 360.0) / 360.0, clamp(s, 0, 100) / 100.0, clamp(v, 0, 100) / 100.0)
    return clamp8(r * 255), clamp8(g * 255), clamp8(b * 255)


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    v = value.strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if len(v) != 6:
        raise ValueError(f"invalid hex color: {value!r}")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{clamp8(r):02X}{clamp8(g):02X}{clamp8(b):02X}"


def kelvin_to_rgb(kelvin: float) -> tuple[int, int, int]:
    k = clamp(kelvin, 1000.0, 40000.0) / 100.0
    if k <= 66.0:
        r = 255.0
        g = 99.4708025861 * math.log(k) - 161.1195681661
        b = 0.0 if k <= 19.0 else 138.5177312231 * math.log(k - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((k - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((k - 60.0) ** -0.0755148492)
        b = 255.0
    return clamp8(r), clamp8(g), clamp8(b)


def rgb_to_kelvin(r: int, g: int, b: int) -> float:
    if r + g + b == 0:
        return 4000.0
    t = clamp((b - r) / 255.0, -1.0, 1.0)
    return clamp(6500.0 - t * 3800.0, 2000.0, 12000.0)


def kelvin_to_cct_channels(kelvin: float) -> tuple[int, int]:
    t = clamp((kelvin - 2700.0) / (6500.0 - 2700.0), 0.0, 1.0)
    return clamp8(255 * (1.0 - t)), clamp8(255 * t)
