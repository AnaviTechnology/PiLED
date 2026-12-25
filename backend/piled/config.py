from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("PILED_DATA_DIR", "data")))
    host: str = os.environ.get("PILED_HOST", "0.0.0.0")
    port: int = int(os.environ.get("PILED_PORT", "8080"))
    # second port for the WLED API, 0 disables it
    wled_port: int = int(os.environ.get("PILED_WLED_PORT", "80"))
    fps: int = int(os.environ.get("PILED_FPS", "40"))
    simulate: bool = field(default_factory=lambda: _env_bool("PILED_SIMULATE", False))
    enable_renderer: bool = field(default_factory=lambda: _env_bool("PILED_RENDER", True))
    static_dir: Path = field(default_factory=lambda: Path(os.environ.get("PILED_STATIC_DIR", "/app/static")))
    log_level: str = os.environ.get("PILED_LOG_LEVEL", "info")

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "piled.db"
