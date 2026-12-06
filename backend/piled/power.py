from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .models import CHANNEL_NAMES, AddressableConfig, AnalogConfig, OutputConfig, OutputKind, PowerSettings


@dataclass
class OutputPowerEstimate:
    output_id: str
    name: str
    estimated_ma: float
    multiplier: float = 1.0
    budget_ma: float | None = None
    voltage: int = 5
    kind: str = "addressable"


@dataclass
class LimitResult:
    enabled: bool
    active: bool
    total_ma: float
    max_ma: float
    remaining_ma: float
    watts: float
    multiplier: float
    reduction_pct: float
    outputs: list[OutputPowerEstimate] = field(default_factory=list)

    @classmethod
    def empty(cls, settings: PowerSettings) -> "LimitResult":
        return cls(
            enabled=settings.limiter_enabled,
            active=False,
            total_ma=0.0,
            max_ma=settings.max_psu_ma,
            remaining_ma=settings.max_psu_ma - settings.safety_reserve_ma,
            watts=0.0,
            multiplier=1.0,
            reduction_pct=0.0,
        )

    def to_dict(self) -> dict:
        return {
            "enabled": self.enabled,
            "active": self.active,
            "estimated_ma": round(self.total_ma, 1),
            "max_ma": self.max_ma,
            "remaining_ma": round(self.remaining_ma, 1),
            "watts": round(self.watts, 2),
            "multiplier": round(self.multiplier, 4),
            "reduction_pct": round(self.reduction_pct, 1),
            "outputs": [
                {
                    "id": o.output_id,
                    "name": o.name,
                    "kind": o.kind,
                    "estimated_ma": round(o.estimated_ma * o.multiplier, 1),
                    "requested_ma": round(o.estimated_ma, 1),
                    "multiplier": round(o.multiplier, 4),
                    "budget_ma": o.budget_ma,
                    "voltage": o.voltage,
                }
                for o in self.outputs
            ],
        }


class PowerLimiter:
    def __init__(self, settings: PowerSettings):
        self.settings = settings

    def update_settings(self, settings: PowerSettings) -> None:
        self.settings = settings

    @staticmethod
    def estimate_addressable(frame: np.ndarray, cfg: AddressableConfig) -> float:
        n, ch = frame.shape
        per_ch = cfg.ma_per_channel or {}
        default = cfg.ma_per_led / max(ch, 1)
        keys = ("r", "g", "b", "w")[:ch]
        m = np.array([per_ch.get(k, default) for k in keys], dtype=np.float64)
        duty = np.asarray(frame, dtype=np.float64) / 255.0
        return cfg.idle_ma * n + float((duty @ m).sum())

    @staticmethod
    def estimate_analog(values: np.ndarray, cfg: AnalogConfig) -> float:
        vals = np.asarray(values, dtype=np.float64).reshape(-1)
        names = CHANNEL_NAMES[cfg.channel_type.value]
        total = 0.0
        for i in range(min(len(vals), len(names))):
            total += float(vals[i]) / 255.0 * float(cfg.max_ma.get(names[i], 500.0))
        return total

    def compute(self, items: list[tuple[OutputConfig, np.ndarray]]) -> LimitResult:
        s = self.settings
        ests: list[OutputPowerEstimate] = []
        total = 0.0
        for out, buf in items:
            if out.kind == OutputKind.addressable and out.addressable is not None:
                ma = self.estimate_addressable(buf, out.addressable)
                kind = "addressable"
            elif out.analog is not None:
                vals = buf.reshape(-1) if buf.ndim == 1 else buf[0]
                ma = self.estimate_analog(vals, out.analog)
                kind = "analog"
            else:
                ma = 0.0
                kind = out.kind.value
            ests.append(
                OutputPowerEstimate(
                    output_id=out.id,
                    name=out.name,
                    estimated_ma=ma,
                    voltage=out.voltage,
                    kind=kind,
                )
            )
            total += ma
        budget = s.max_psu_ma - s.safety_reserve_ma
        if not s.limiter_enabled or total <= 0 or budget <= 0:
            global_mult = 1.0
        else:
            global_mult = min(1.0, budget / total)
        watts = 0.0
        for out, est in zip([i[0] for i in items], ests):
            mult = global_mult
            budget_ma = None
            if s.per_output_enabled and out.power.limiter_enabled and est.estimated_ma > 0:
                budget_ma = out.power.max_ma
                mult = min(mult, min(1.0, out.power.max_ma / est.estimated_ma))
            est.multiplier = mult
            est.budget_ma = budget_ma
            watts += est.estimated_ma * mult / 1000.0 * out.voltage
        active = s.limiter_enabled and global_mult < 1.0
        return LimitResult(
            enabled=s.limiter_enabled,
            active=active,
            total_ma=total * global_mult,
            max_ma=s.max_psu_ma,
            remaining_ma=max(0.0, budget - total * global_mult),
            watts=watts,
            multiplier=global_mult,
            reduction_pct=0.0 if global_mult >= 1.0 else (1.0 - global_mult) * 100.0,
            outputs=ests,
        )
