from __future__ import annotations

import threading
import uuid

from .drivers import LedDriver, create_driver
from .models import OutputConfig, OutputKind, Segment
from .store import Store


class OutputRuntime:
    def __init__(self, config: OutputConfig, driver: LedDriver, segments: list[Segment]):
        self.config = config
        self.driver = driver
        self.segments: list[Segment] = segments


class OutputManager:
    def __init__(self, store: Store, simulate: bool = False):
        self.store = store
        self.simulate = simulate
        self.lock = threading.RLock()
        self._outputs: dict[str, OutputRuntime] = {}

    def load_all(self) -> None:
        with self.lock:
            for data in self.store.list_outputs():
                cfg = OutputConfig(**data)
                driver = create_driver(cfg, self.simulate)
                segs = self._fit_segments(cfg, [Segment(**s) for s in self.store.get_segments(cfg.id)])
                self._outputs[cfg.id] = OutputRuntime(cfg, driver, segs)

    def _fit_segments(self, config: OutputConfig, segments: list[Segment]) -> list[Segment]:
        """Clamp segments into the output's current address range (e.g. after the
        LED count changed) and drop ones that became empty or overlap."""
        if config.kind != OutputKind.addressable:
            return []
        n = config.length
        fitted: list[Segment] = []
        occupied: list[tuple[int, int]] = []
        for s in sorted(segments, key=lambda x: x.start):
            if n <= 0:
                break
            start = max(0, min(s.start, n - 1))
            stop = min(s.stop, n)
            if start >= stop:
                continue
            if any(start < b and a < stop for a, b in occupied):
                continue
            occupied.append((start, stop))
            fitted.append(s.model_copy(update={"start": start, "stop": stop}))
        return fitted

    def _check_overlap(self, start: int, length: int, ignore_id: str | None = None) -> None:
        for oid, rt in self._outputs.items():
            if oid == ignore_id or rt.config.kind != OutputKind.addressable:
                continue
            s = rt.config.start_index
            e = s + rt.config.length
            if start < e and s < start + length:
                raise ValueError(
                    f"address range [{start},{start + length}) overlaps output "
                    f"'{rt.config.name}' [{s},{e})"
                )

    def add(self, config: OutputConfig) -> OutputRuntime:
        with self.lock:
            if not config.id:
                config.id = uuid.uuid4().hex[:8]
            if config.id in self._outputs:
                raise ValueError(f"output id '{config.id}' already exists")
            if config.kind == OutputKind.addressable:
                self._check_overlap(config.start_index, config.length)
            driver = create_driver(config, self.simulate)
            rt = OutputRuntime(config, driver, [])
            self._outputs[config.id] = rt
            self.store.upsert_output(config.model_dump(mode="json"))
            self.store.set_segments(config.id, [])
            return rt

    def update(self, config: OutputConfig) -> OutputRuntime:
        with self.lock:
            old = self._require(config.id)
            if config.kind == OutputKind.addressable:
                self._check_overlap(config.start_index, config.length, ignore_id=config.id)
            hw_changed = (
                old.config.kind != config.kind
                or old.config.addressable != config.addressable
                or old.config.analog != config.analog
            )
            if hw_changed:
                old.driver.shutdown()
                driver = create_driver(config, self.simulate)
            else:
                driver = old.driver
            # LED count may have changed: clamp segments into the new range
            segments = self._fit_segments(config, old.segments)
            rt = OutputRuntime(config, driver, segments)
            self._outputs[config.id] = rt
            self.store.upsert_output(config.model_dump(mode="json"))
            self.store.set_segments(config.id, [s.model_dump(mode="json") for s in segments])
            return rt

    def remove(self, output_id: str) -> None:
        with self.lock:
            rt = self._outputs.pop(output_id, None)
            if rt is None:
                raise KeyError(output_id)
            rt.driver.shutdown()
            self.store.delete_output(output_id)

    def set_enabled(self, output_id: str, enabled: bool) -> None:
        with self.lock:
            rt = self._require(output_id)
            rt.config.enabled = enabled
            self.store.upsert_output(rt.config.model_dump(mode="json"))

    def set_brightness(self, output_id: str, brightness: int) -> None:
        with self.lock:
            rt = self._require(output_id)
            rt.config.brightness = max(0, min(100, int(brightness)))  # 0-100 %
            self.store.upsert_output(rt.config.model_dump(mode="json"))

    def get(self, output_id: str) -> OutputRuntime:
        with self.lock:
            return self._require(output_id)

    def _require(self, output_id: str) -> OutputRuntime:
        if output_id not in self._outputs:
            raise KeyError(output_id)
        return self._outputs[output_id]

    def list(self) -> list[OutputRuntime]:
        with self.lock:
            return list(self._outputs.values())

    def address_space(self) -> dict:
        with self.lock:
            ranges = [
                {
                    "id": rt.config.id,
                    "name": rt.config.name,
                    "start": rt.config.start_index,
                    "stop": rt.config.start_index + rt.config.length,
                }
                for rt in self._outputs.values()
                if rt.config.kind == OutputKind.addressable
            ]
            length = max((r["stop"] for r in ranges), default=0)
            return {"length": length, "ranges": ranges}

    def set_segments(self, output_id: str, segments: list[Segment]) -> None:
        with self.lock:
            rt = self._require(output_id)
            self._validate_segments(rt.config, segments)
            rt.segments = list(segments)
            self.store.set_segments(output_id, [s.model_dump(mode="json") for s in segments])

    def get_segments(self, output_id: str) -> list[Segment]:
        with self.lock:
            return list(self._require(output_id).segments)

    def _validate_segments(self, config: OutputConfig, segments: list[Segment]) -> None:
        if config.kind != OutputKind.addressable:
            if segments:
                raise ValueError("analog outputs do not support pixel segments")
            return
        n = config.length
        occupied: list[tuple[int, int]] = []
        for i, s in enumerate(segments):
            if not (0 <= s.start < s.stop <= n):
                raise ValueError(f"segment {i}: invalid range [{s.start},{s.stop}) for {n} LEDs")
            for a, b in occupied:
                if s.start < b and a < s.stop:
                    raise ValueError(f"segment {i} overlaps another segment on this output")
            occupied.append((s.start, s.stop))

    def shutdown_all(self) -> None:
        with self.lock:
            for rt in self._outputs.values():
                try:
                    rt.driver.shutdown()
                except Exception:
                    pass
            self._outputs.clear()
