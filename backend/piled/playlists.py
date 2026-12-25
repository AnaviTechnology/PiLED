"""Playlists: presets shown one after another on a timer.

AI-generated (OpenCode).

A playlist is stored like a preset (they share ids, as in WLED) with
data = {"playlist": {...}}.
"""
from __future__ import annotations

import random
import time

from .models import Playlist


class PlaylistPlayer:
    def __init__(self, engine):
        self.engine = engine
        self.playing: int = -1  # id of the running playlist, -1 if none
        self._clear()

    def _clear(self) -> None:
        self._playlist: Playlist | None = None
        self._queue: list = []
        self._passes = 0
        self._deadline = 0.0

    # --- storage ------------------------------------------------------------

    def list(self) -> list[dict]:
        return [
            {"id": p["id"], "name": p["name"], "quick": p["quick"], **p["data"]["playlist"]}
            for p in self.engine.store.list_presets()
            if "playlist" in p["data"]
        ]

    def save(self, playlist: Playlist, playlist_id: int | None = None) -> int:
        store = self.engine.store
        with self.engine.lock:
            if playlist_id is not None:
                existing = store.get_preset(playlist_id)
                if existing is None or "playlist" not in existing["data"]:
                    raise KeyError(playlist_id)
            used = [i.preset for i in playlist.items]
            if playlist.end is not None:
                used.append(playlist.end)
            for preset_id in used:
                preset = store.get_preset(preset_id)
                if preset is None or "playlist" in preset["data"]:
                    raise ValueError(f"unknown preset {preset_id}")
            data = playlist.model_dump(mode="json", exclude={"name", "quick"})
            saved = store.save_preset(playlist.name, playlist.quick, {"playlist": data}, playlist_id)
            if saved == self.playing:
                self.start(saved)
            return saved

    # --- playback -----------------------------------------------------------

    def start(self, playlist_id: int) -> None:
        with self.engine.lock:
            p = self.engine.store.get_preset(playlist_id)
            if p is None or "playlist" not in p["data"]:
                raise KeyError(playlist_id)
            self._clear()
            self._playlist = Playlist(name=p["name"], **p["data"]["playlist"])
            self.playing = playlist_id
            self._queue = self._new_pass()
            self.next()

    def stop(self) -> None:
        with self.engine.lock:
            self.playing = -1
            self._clear()

    def _new_pass(self) -> list:
        items = list(self._playlist.items)
        if self._playlist.shuffle:
            random.shuffle(items)
        return items

    def next(self) -> None:
        """Show the next entry, if a playlist is running."""
        with self.engine.lock:
            if self._playlist is None:
                return
            # a second pass over the queue ends a playlist of deleted presets
            for _ in range(2 * len(self._playlist.items)):
                if not self._queue:
                    self._passes += 1
                    if self._playlist.repeat and self._passes >= self._playlist.repeat:
                        self._finish()
                        return
                    self._queue = self._new_pass()
                item = self._queue.pop(0)
                if self.engine.presets.apply(item.preset):
                    self._deadline = time.monotonic() + item.duration
                    return
            self.stop()

    def _finish(self) -> None:
        end = self._playlist.end
        self.stop()
        if end is not None:
            self.engine.presets.apply(end)

    def tick(self, now: float | None = None) -> None:
        with self.engine.lock:
            if self._playlist is not None and (now or time.monotonic()) >= self._deadline:
                self.next()
