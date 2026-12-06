from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np
from pydantic import BaseModel


class DriverUnavailable(Exception):
    pass


class DriverCapabilities(BaseModel):
    kind: str
    hardware: bool
    protocol: str = ""
    pixels: int = 0
    channels: int = 0
    rgbw: bool = False
    max_fps: int = 60


class DriverStatus(BaseModel):
    ok: bool = True
    error: str = ""
    fps: float = 0.0
    detail: str = ""


class LedDriver(ABC):
    @abstractmethod
    def init(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def shutdown(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def write(self, frame: np.ndarray) -> None:
        raise NotImplementedError

    @abstractmethod
    def status(self) -> DriverStatus:
        raise NotImplementedError

    @abstractmethod
    def capabilities(self) -> DriverCapabilities:
        raise NotImplementedError
