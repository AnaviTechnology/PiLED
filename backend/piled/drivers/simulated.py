from __future__ import annotations

import threading

import numpy as np

from .base import DriverCapabilities, DriverStatus, LedDriver


class SimulatedDriver(LedDriver):
    def __init__(self, kind: str, pixels: int = 0, channels: int = 0, rgbw: bool = False,
                 protocol: str = "SIMULATED"):
        self._kind = kind
        self._pixels = pixels
        self._channels = channels
        self._rgbw = rgbw
        self._protocol = protocol
        shape = (pixels, channels) if kind == "addressable" else (channels,)
        self._frame = np.zeros(shape, dtype=np.uint8)
        self._lock = threading.Lock()
        self._status = DriverStatus(ok=True, detail="simulated output (no LED hardware present)")

    def init(self) -> None:
        pass

    def shutdown(self) -> None:
        with self._lock:
            self._frame[:] = 0
            self._status = DriverStatus(ok=True, fps=self._status.fps, detail="simulated output (off)")

    def write(self, frame: np.ndarray) -> None:
        with self._lock:
            frame = np.asarray(frame, dtype=np.uint8)
            if frame.shape != self._frame.shape:
                self._frame = np.zeros(frame.shape, dtype=np.uint8)
            np.copyto(self._frame, frame)

    def set_fps(self, fps: float) -> None:
        with self._lock:
            self._status = DriverStatus(ok=True, fps=fps, detail=self._status.detail)

    def last_frame(self) -> np.ndarray:
        with self._lock:
            return self._frame.copy()

    def status(self) -> DriverStatus:
        with self._lock:
            return self._status.model_copy()

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            kind=self._kind,
            hardware=False,
            protocol=self._protocol,
            pixels=self._pixels,
            channels=self._channels,
            rgbw=self._rgbw,
            max_fps=60,
        )
