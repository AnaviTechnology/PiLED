from __future__ import annotations

from .models import Segment


class PresetManager:
    def __init__(self, engine):
        self.engine = engine

    def list(self) -> list[dict]:
        return self.engine.store.list_presets()

    def get(self, preset_id: int) -> dict | None:
        return self.engine.store.get_preset(preset_id)

    def snapshot(self) -> dict:
        eng = self.engine
        with eng.lock:
            return {
                "state": dict(eng.state),
                "outputs": {
                    rt.config.id: {
                        "brightness": rt.config.brightness,
                        "segments": [s.model_dump(mode="json") for s in rt.segments],
                    }
                    for rt in eng.outputs.list()
                },
            }

    def save(self, name: str, quick: str = "", preset_id: int | None = None) -> int:
        return self.engine.store.save_preset(name, quick, self.snapshot(), preset_id)

    def delete(self, preset_id: int) -> None:
        self.engine.store.delete_preset(preset_id)

    def load(self, preset_id: int) -> dict:
        eng = self.engine
        p = self.engine.store.get_preset(preset_id)
        if p is None:
            raise KeyError(preset_id)
        data = p["data"]
        with eng.lock:
            st = data.get("state", {})
            for k in eng.state:
                if k in st:
                    eng.state[k] = st[k]
            for oid, od in (data.get("outputs") or {}).items():
                try:
                    rt = eng.outputs.get(oid)
                except KeyError:
                    continue
                if "brightness" in od:
                    rt.config.brightness = max(0, min(255, int(od["brightness"])))
                    eng.store.upsert_output(rt.config.model_dump(mode="json"))
                if od.get("segments"):
                    eng.outputs.set_segments(oid, [Segment(**s) for s in od["segments"]])
        return p
