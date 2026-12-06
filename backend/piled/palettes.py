from __future__ import annotations

import numpy as np

from .models import Palette


class PaletteSampler:
    def __init__(self, stops: list[list[int]]):
        arr = np.asarray(stops, dtype=np.float32)
        if arr.ndim != 2 or arr.shape[1] != 3 or len(arr) < 2:
            arr = np.array([[0, 0, 0], [255, 255, 255]], dtype=np.float32)
        self.stops = arr

    def sample(self, t: float) -> tuple[int, int, int]:
        n = len(self.stops)
        x = (t % 1.0) * (n - 1)
        i = int(x)
        f = x - i
        c = self.stops[-1] if i >= n - 1 else self.stops[i] * (1 - f) + self.stops[i + 1] * f
        return int(c[0]), int(c[1]), int(c[2])

    def sample_array(self, t: np.ndarray) -> np.ndarray:
        n = len(self.stops)
        x = np.mod(t, 1.0) * (n - 1)
        i = np.clip(x.astype(int), 0, n - 2)
        f = (x - i)[..., None]
        return self.stops[i] * (1 - f) + self.stops[i + 1] * f


def _gradient(name: str, stops: list[tuple[float, int, int, int]]) -> Palette:
    colors = []
    for _, r, g, b in sorted(stops, key=lambda s: s[0]):
        colors.append([r, g, b])
    pid = name.lower().replace(" ", "_")
    return Palette(id=pid, name=name, colors=colors)


BUILTIN_PALETTES: list[Palette] = [
    Palette(id="default", name="Default", colors=[[255, 255, 255], [0, 128, 0], [0, 0, 255]]),
    _gradient("Rainbow", [(0, 255, 0, 0), (0.17, 255, 127, 0), (0.33, 255, 255, 0), (0.5, 0, 255, 0), (0.67, 0, 255, 255), (0.83, 0, 0, 255), (1, 143, 0, 255)]),
    _gradient("Party", [(0, 255, 0, 255), (0.25, 255, 0, 0), (0.5, 0, 255, 0), (0.75, 0, 0, 255), (1, 255, 255, 0)]),
    _gradient("Cloud", [(0, 180, 220, 255), (0.5, 220, 230, 255), (1, 255, 255, 255)]),
    _gradient("Lava", [(0, 0, 0, 0), (0.4, 120, 0, 0), (0.7, 255, 30, 0), (1, 255, 200, 0)]),
    _gradient("Ocean", [(0, 0, 20, 80), (0.4, 0, 80, 160), (0.7, 0, 160, 220), (1, 120, 220, 255)]),
    _gradient("Forest", [(0, 0, 40, 0), (0.4, 0, 90, 10), (0.7, 10, 160, 40), (1, 60, 220, 90)]),
    _gradient("Sunset", [(0, 40, 0, 80), (0.3, 160, 20, 60), (0.6, 255, 90, 20), (1, 255, 200, 120)]),
    _gradient("Ice", [(0, 200, 240, 255), (0.5, 120, 200, 255), (1, 255, 255, 255)]),
    _gradient("Candy", [(0, 255, 0, 120), (0.5, 255, 80, 200), (1, 255, 160, 240)]),
]

_BUILTIN_BY_ID = {p.id: p for p in BUILTIN_PALETTES}


def builtin_palette_ids() -> list[str]:
    return list(_BUILTIN_BY_ID.keys())


def get_builtin_palette(pid: str) -> Palette | None:
    return _BUILTIN_BY_ID.get(pid)
