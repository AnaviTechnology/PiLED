"""Software PWM for analog strips on any GPIO, e.g. ANAVI Light pHAT.

AI-generated (OpenCode). Uses gpiozero (with lgpio), like the ANAVI examples.
"""
from __future__ import annotations

import threading

import numpy as np

from ..models import AnalogConfig
from .base import DriverCapabilities, DriverStatus, DriverUnavailable, LedDriver


class SoftPwmDriver(LedDriver):
    def __init__(self, cfg: AnalogConfig, pin_factory=None):
        self._cfg = cfg
        self._factory = pin_factory
        self._lock = threading.Lock()
        self._devices: list = []
        self._duty: list[float] = []
        self._status = DriverStatus(ok=False, detail="not initialized")

    def init(self) -> None:
        from gpiozero import PWMOutputDevice

        if not self._cfg.channels:
            raise DriverUnavailable("no PWM channels configured")
        try:
            for ch in self._cfg.channels:
                self._devices.append(PWMOutputDevice(
                    ch.gpio, initial_value=float(ch.inverted),
                    frequency=self._cfg.pwm_frequency, pin_factory=self._factory,
                ))
        except Exception:
            self.shutdown()
            raise
        self._duty = [float(ch.inverted) for ch in self._cfg.channels]
        gpios = ", ".join(f"GPIO{ch.gpio}" for ch in self._cfg.channels)
        self._status = DriverStatus(ok=True, detail=f"software PWM on {gpios} @ {self._cfg.pwm_frequency} Hz")

    def shutdown(self) -> None:
        from gpiozero import InputDevice

        with self._lock:
            for ch, device in zip(self._cfg.channels, self._devices):
                device.close()
                # gpiozero leaves the pin floating, which could keep the strip
                # lit, so pull it to the "off" level
                InputDevice(ch.gpio, pull_up=ch.inverted, pin_factory=self._factory).close()
            self._devices = []
            self._status = DriverStatus(ok=True, detail="shutdown (PWM off)")

    def write(self, frame: np.ndarray) -> None:
        with self._lock:
            if not self._devices:
                raise DriverUnavailable("driver not initialized")
            values = np.asarray(frame, dtype=np.float64).reshape(-1)
            for i, (ch, device) in enumerate(zip(self._cfg.channels, self._devices)):
                if i >= len(values):
                    break
                duty = float(np.clip(values[i], 0, 255)) / 255.0
                if ch.inverted:
                    duty = 1.0 - duty
                # setting the value restarts the PWM, so only do it on changes
                if duty != self._duty[i]:
                    device.value = duty
                    self._duty[i] = duty

    def status(self) -> DriverStatus:
        with self._lock:
            return self._status.model_copy()

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            kind="analog", hardware=True, protocol="sw PWM",
            channels=len(self._cfg.channels), max_fps=60,
        )
