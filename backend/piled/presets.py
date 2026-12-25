from __future__ import annotations

from .models import Segment, normalize_brightness


class PresetManager:
    def __init__(self, engine):
        self.engine = engine

    def list(self) -> list[dict]:
        return [p for p in self.engine.store.list_presets() if "playlist" not in p["data"]]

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
        if self.engine.player.playing == preset_id:
            self.engine.player.stop()
        self.engine.store.delete_preset(preset_id)

    def load(self, preset_id: int) -> dict:
        """Load a preset or start a playlist, on request of a user."""
        eng = self.engine
        with eng.lock:
            p = eng.store.get_preset(preset_id)
            if p is None:
                raise KeyError(preset_id)
            if "playlist" in p["data"]:
                eng.player.start(preset_id)
            else:
                eng.player.stop()
                self.apply(preset_id)
            return p

    def apply(self, preset_id: int) -> bool:
        """Show a preset, leaving a running playlist alone."""
        eng = self.engine
        with eng.lock:
            p = eng.store.get_preset(preset_id)
            if p is None or "playlist" in p["data"]:
                return False
            data = p["data"]
            st = data.get("state", {})
            for k in eng.state:
                if k in st:
                    eng.state[k] = st[k]
            if "brightness" in st:
                eng.state["brightness"] = normalize_brightness(st["brightness"])
            if "on" in st:
                # keep the on <=> brightness>0 invariant (legacy presets may store both)
                eng.state["on"] = bool(st["on"])
                if not eng.state["on"]:
                    if eng.state.get("brightness", 0) > 0:
                        eng.last_brightness = eng.state["brightness"]
                    eng.state["brightness"] = 0
                elif int(eng.state.get("brightness", 0)) == 0:
                    eng.state["brightness"] = eng.last_brightness
            for oid, od in (data.get("outputs") or {}).items():
                try:
                    rt = eng.outputs.get(oid)
                except KeyError:
                    continue
                if "brightness" in od:
                    rt.config.brightness = normalize_brightness(od["brightness"])
                    eng.store.upsert_output(rt.config.model_dump(mode="json"))
                if "segments" in od:
                    # the strip may be shorter than when the preset was saved
                    segments = [Segment(**s) for s in od["segments"]]
                    eng.outputs.set_segments(oid, eng.outputs._fit_segments(rt.config, segments))
            eng.check_effect()
            eng.current_preset = preset_id
        return True
