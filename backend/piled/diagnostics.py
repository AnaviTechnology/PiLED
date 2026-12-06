from __future__ import annotations

import platform
import time
from collections import deque

import psutil

from . import __version__


class Diagnostics:
    def __init__(self) -> None:
        self.started = time.time()
        self._errors: deque = deque(maxlen=100)

    def error(self, source: str, message: str) -> None:
        self._errors.append(
            {"ts": round(time.time(), 3), "source": source, "message": str(message)}
        )

    def errors(self) -> list[dict]:
        return list(self._errors)

    def info(self, extra: dict | None = None) -> dict:
        d = {
            "version": __version__,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "uptime_s": round(time.time() - self.started, 1),
            "cpu_percent": psutil.cpu_percent(interval=None),
            "memory": dict(psutil.virtual_memory()._asdict()),
            "errors": self.errors(),
        }
        if extra:
            d.update(extra)
        return d
