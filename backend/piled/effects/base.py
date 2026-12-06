from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np

from ..palettes import PaletteSampler


@dataclass
class ParamSpec:
    name: str
    label: str
    type: str = "int"
    min: float = 0
    max: float = 255
    default: float = 128
    step: float = 1


@dataclass
class EffectMeta:
    id: str
    name: str
    description: str = ""
    params: list[ParamSpec] = field(default_factory=list)
    supports_palette: bool = False
    analog: bool = False
    rgbw: bool = True

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "params": [vars(p) for p in self.params],
            "supports_palette": self.supports_palette,
            "analog": self.analog,
            "rgbw": self.rgbw,
        }


def set_color(buf: np.ndarray, rgb: list[float]) -> None:
    buf[:, 0:3] = rgb[:3]
    if buf.shape[1] > 3:
        buf[:, 3] = min(rgb[0], rgb[1], rgb[2])


class Effect(ABC):
    meta: EffectMeta

    def __init__(self) -> None:
        self._state: dict = {}

    @abstractmethod
    def render(
        self,
        buf: np.ndarray,
        t: float,
        speed: float,
        intensity: float,
        colors: list[list[int]],
        palette: PaletteSampler | None,
    ) -> None:
        raise NotImplementedError

    @staticmethod
    def rate(speed: float) -> float:
        return 0.2 + (max(0.0, min(255.0, speed)) / 255.0) * 4.8

    def _state_for(self, n: int) -> np.ndarray:
        arr = self._state.get("arr")
        if arr is None or arr.shape[0] != n:
            arr = np.zeros(n, dtype=np.float32)
            self._state["arr"] = arr
        return arr
