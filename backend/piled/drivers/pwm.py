from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from ..models import AnalogConfig
from .base import DriverCapabilities, DriverStatus, DriverUnavailable, LedDriver

SYSFS_PWM = Path("/sys/class/pwm")


class PwmDriver(LedDriver):
    def __init__(self, cfg: AnalogConfig):
        self._cfg = cfg
        self._lock = threading.Lock()
        self._paths: list[Path] = []
        self._period_ns = 0
        self._status = DriverStatus(ok=False, detail="not initialized")

    def _write(self, path: Path, value: str) -> None:
        path.write_text(value)

    def init(self) -> None:
        if not SYSFS_PWM.is_dir():
            raise DriverUnavailable("/sys/class/pwm not available")
        if not self._cfg.channels:
            raise DriverUnavailable("no PWM channels configured")
        self._period_ns = round(1e9 / self._cfg.pwm_frequency)
        for ch in self._cfg.channels:
            chip = SYSFS_PWM / f"pwmchip{ch.chip}"
            if not chip.is_dir():
                raise DriverUnavailable(f"{chip} not found")
            pwm = chip / f"pwm{ch.channel}"
            if not pwm.is_dir():
                self._write(chip / "export", str(ch.channel))
                if not pwm.is_dir():
                    raise DriverUnavailable(f"cannot export {pwm}")
            self._write(pwm / "period", str(self._period_ns))
            self._write(pwm / "duty_cycle", "0")
            self._write(pwm / "enable", "1")
            self._paths.append(pwm)
        self._status = DriverStatus(
            ok=True,
            detail=f"sysfs PWM x{len(self._paths)} @ {self._cfg.pwm_frequency} Hz "
                   f"(12V/24V analog strip via MOSFET, e.g. Anavi Light pHAT wiring)",
        )

    def shutdown(self) -> None:
        with self._lock:
            for pwm in self._paths:
                try:
                    self._write(pwm / "duty_cycle", "0")
                    self._write(pwm / "enable", "0")
                except OSError:
                    pass
            self._paths = []
            self._status = DriverStatus(ok=True, detail="shutdown (PWM off)")

    def write(self, frame: np.ndarray) -> None:
        with self._lock:
            if not self._paths:
                raise DriverUnavailable("driver not initialized")
            values = np.asarray(frame, dtype=np.float64).reshape(-1)
            steps = float((1 << self._cfg.pwm_resolution) - 1)
            for i, pwm in enumerate(self._paths):
                if i >= len(values):
                    break
                ch_cfg = self._cfg.channels[i]
                duty01 = float(np.clip(values[i], 0, 255)) / 255.0
                if ch_cfg.inverted:
                    duty01 = 1.0 - duty01
                duty_ns = int(round(duty01 * steps) / steps * self._period_ns)
                self._write(pwm / "duty_cycle", str(duty_ns))

    def status(self) -> DriverStatus:
        with self._lock:
            return self._status.model_copy()

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            kind="analog",
            hardware=True,
            protocol="PWM",
            channels=len(self._cfg.channels),
            max_fps=120,
        )
