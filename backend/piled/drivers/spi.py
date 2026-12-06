from __future__ import annotations

import threading

import numpy as np

from ..models import LedProtocol, OutputConfig
from .base import DriverCapabilities, DriverStatus, DriverUnavailable, LedDriver

try:
    import spidev
except Exception:
    spidev = None

SPI_BUS_DEVICE = {18: (0, 0), 19: (0, 1), 21: (0, 0)}


class SpiDriver(LedDriver):
    def __init__(self, output: OutputConfig):
        if spidev is None:
            raise DriverUnavailable("spidev not installed")
        cfg = output.addressable
        if cfg is None or cfg.protocol not in (LedProtocol.APA102, LedProtocol.SK9822):
            raise DriverUnavailable("unsupported protocol for SPI driver")
        self._cfg = cfg
        self._protocol = cfg.protocol
        self._lock = threading.Lock()
        self._spi = None
        self._status = DriverStatus(ok=False, detail="not initialized")
        self._channels = 4 if cfg.rgbw else 3

    def init(self) -> None:
        cfg = self._cfg
        bus, device = SPI_BUS_DEVICE.get(cfg.data_gpio, (0, 0))
        spi = spidev.SpiDev()
        spi.open(bus, device)
        spi.max_speed_hz = 8_000_000 if self._protocol == LedProtocol.APA102 else 20_000_000
        spi.mode = 0
        self._spi = spi
        self._status = DriverStatus(ok=True, detail=f"SPI bus {bus} device {device} ({self._protocol.value})")

    def shutdown(self) -> None:
        with self._lock:
            if self._spi is not None:
                self.write(np.zeros((self._cfg.led_count, self._channels), dtype=np.uint8))
                self._spi.close()
                self._spi = None
            self._status = DriverStatus(ok=True, detail="shutdown (LEDs off)")

    def write(self, frame: np.ndarray) -> None:
        with self._lock:
            if self._spi is None:
                raise DriverUnavailable("driver not initialized")
            frame = np.asarray(frame, dtype=np.uint8)
            n = min(frame.shape[0], self._cfg.led_count)
            if self._protocol == LedProtocol.APA102:
                data = bytearray([0, 0, 0, 0])
                for i in range(n):
                    j = n - 1 - i if self._cfg.reverse else i
                    r, g, b = int(frame[j, 0]), int(frame[j, 1]), int(frame[j, 2])
                    w = int(frame[j, 3]) if (self._channels == 4 and frame.shape[1] > 3) else 0
                    data += bytes([0xFF, b, g, r, w]) if self._channels == 4 else bytes([0xFF, b, g, r])
                end = (n + 1) // 2 + 4
                data += b"\xff" * max(end, 4)
            else:
                data = bytearray([0, 0, 0, 0])
                for i in range(n):
                    j = n - 1 - i if self._cfg.reverse else i
                    r, g, b = int(frame[j, 0]), int(frame[j, 1]), int(frame[j, 2])
                    w = int(frame[j, 3]) if (self._channels == 4 and frame.shape[1] > 3) else 0
                    frame_bytes = bytes([0xE0 | 31, b, g, r, w]) if self._channels == 4 else bytes([0xE0 | 31, b, g, r])
                    data += frame_bytes
                data += b"\xff\xff\xff\xff"
            self._spi.writebytes(list(data))

    def status(self) -> DriverStatus:
        with self._lock:
            return self._status.model_copy()

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            kind="addressable",
            hardware=True,
            protocol=self._protocol.value,
            pixels=self._cfg.led_count,
            channels=self._channels,
            rgbw=self._cfg.rgbw,
            max_fps=60,
        )
