from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

SCHEMA_VERSION = 3

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outputs (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS segments (output_id TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS presets (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, quick TEXT NOT NULL DEFAULT '', data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS palettes (id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_segments_output ON segments(output_id);
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'user', enabled INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL, theme TEXT NOT NULL DEFAULT 'dark');
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, role TEXT NOT NULL, expires_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(username);
"""


class Store:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._migrate()

    def _migrate(self) -> None:
        with self._lock:
            table = self._db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='meta'"
            ).fetchone()
            version = 0
            if table:
                row = self._db.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
                version = int(row["value"]) if row else 0
            if version < SCHEMA_VERSION:
                self._db.executescript(SCHEMA)
                if version < 3:
                    cols = [r["name"] for r in self._db.execute("PRAGMA table_info(users)").fetchall()]
                    if "theme" not in cols:
                        self._db.execute("ALTER TABLE users ADD COLUMN theme TEXT NOT NULL DEFAULT 'dark'")
                self._db.execute(
                    "INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)",
                    (str(SCHEMA_VERSION),),
                )
                self._db.commit()
            self._bootstrap_admin()

    def _bootstrap_admin(self) -> None:
        row = self._db.execute("SELECT COUNT(*) AS c FROM users").fetchone()
        if row and row["c"] == 0:
            from .security import hash_password

            self._db.execute(
                "INSERT INTO users(username,password_hash,role,enabled,created) VALUES(?,?,?,?,?)",
                ("admin", hash_password("admin"), "admin", 1, time.time()),
            )
            self._db.commit()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def list_users(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT username, role, enabled, created, theme FROM users ORDER BY username"
            ).fetchall()
            return [
                {"username": r["username"], "role": r["role"], "enabled": bool(r["enabled"]), "created": r["created"], "theme": r["theme"]}
                for r in rows
            ]

    def list_users_full(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT username, password_hash, role, enabled, created, theme FROM users").fetchall()
            return [
                {"username": r["username"], "password_hash": r["password_hash"], "role": r["role"], "enabled": bool(r["enabled"]), "created": r["created"], "theme": r["theme"]}
                for r in rows
            ]

    def get_user(self, username: str) -> Optional[dict]:
        with self._lock:
            row = self._db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["enabled"] = bool(d["enabled"])
            return d

    def get_user_public(self, username: str) -> Optional[dict]:
        u = self.get_user(username)
        if u is None:
            return None
        u.pop("password_hash", None)
        return u

    def upsert_user(self, username: str, password_hash: str, role: str, enabled: bool, theme: str | None = None) -> None:
        with self._lock:
            row = self._db.execute(
                "SELECT theme, created FROM users WHERE username=?", (username,)
            ).fetchone()
            if theme is None:
                theme = row["theme"] if row else "dark"
            created = row["created"] if row else time.time()
            self._db.execute(
                "INSERT OR REPLACE INTO users(username,password_hash,role,enabled,created,theme) VALUES(?,?,?,?,?,?)",
                (username, password_hash, role, 1 if enabled else 0, created, theme),
            )
            self._db.commit()

    def set_user_theme(self, username: str, theme: str) -> None:
        with self._lock:
            self._db.execute("UPDATE users SET theme=? WHERE username=?", (theme, username))
            self._db.commit()

    def delete_user(self, username: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM users WHERE username=?", (username,))
            self._db.commit()

    def count_admins(self) -> int:
        with self._lock:
            row = self._db.execute(
                "SELECT COUNT(*) AS c FROM users WHERE role='admin' AND enabled=1"
            ).fetchone()
            return int(row["c"]) if row else 0

    def create_session(self, username: str, role: str, days: float) -> str:
        token = secrets.token_urlsafe(32)
        expires_at = time.time() + days * 86400.0
        with self._lock:
            self._db.execute(
                "INSERT INTO sessions(token_hash, username, role, expires_at) VALUES(?,?,?,?)",
                (hashlib.sha256(token.encode("utf-8")).hexdigest(), username, role, expires_at),
            )
            self._db.commit()
        return token

    def get_session(self, thash: str) -> Optional[dict]:
        with self._lock:
            row = self._db.execute(
                "SELECT username, role, expires_at FROM sessions WHERE token_hash=?", (thash,)
            ).fetchone()
            if not row:
                return None
            if row["expires_at"] < time.time():
                self._db.execute("DELETE FROM sessions WHERE token_hash=?", (thash,))
                self._db.commit()
                return None
            return {"username": row["username"], "role": row["role"], "expires_at": row["expires_at"]}

    def delete_session(self, thash: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE token_hash=?", (thash,))
            self._db.commit()

    def delete_sessions_for_user(self, username: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE username=?", (username,))
            self._db.commit()

    def cleanup_sessions(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
            self._db.commit()

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return json.loads(row["value"]) if row else default

    def set_setting(self, key: str, value: Any) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value))
            )
            self._db.commit()

    def all_settings(self) -> dict[str, Any]:
        with self._lock:
            rows = self._db.execute("SELECT key, value FROM settings").fetchall()
            return {r["key"]: json.loads(r["value"]) for r in rows}

    def upsert_output(self, data: dict) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO outputs(id,data) VALUES(?,?)",
                (data["id"], json.dumps(data)),
            )
            self._db.commit()

    def delete_output(self, output_id: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM outputs WHERE id=?", (output_id,))
            self._db.execute("DELETE FROM segments WHERE output_id=?", (output_id,))
            self._db.commit()

    def list_outputs(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT data FROM outputs ORDER BY rowid").fetchall()
            return [json.loads(r["data"]) for r in rows]

    def get_output(self, output_id: str) -> Optional[dict]:
        with self._lock:
            row = self._db.execute("SELECT data FROM outputs WHERE id=?", (output_id,)).fetchone()
            return json.loads(row["data"]) if row else None

    def set_segments(self, output_id: str, segments: list[dict]) -> None:
        with self._lock:
            self._db.execute("DELETE FROM segments WHERE output_id=?", (output_id,))
            self._db.executemany(
                "INSERT INTO segments(output_id,data) VALUES(?,?)",
                [(output_id, json.dumps(s)) for s in segments],
            )
            self._db.commit()

    def get_segments(self, output_id: str) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT data FROM segments WHERE output_id=? ORDER BY rowid", (output_id,)
            ).fetchall()
            return [json.loads(r["data"]) for r in rows]

    def list_presets(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT id, name, quick, data FROM presets ORDER BY id").fetchall()
            return [
                {"id": r["id"], "name": r["name"], "quick": r["quick"], "data": json.loads(r["data"])}
                for r in rows
            ]

    def get_preset(self, preset_id: int) -> Optional[dict]:
        with self._lock:
            row = self._db.execute(
                "SELECT id, name, quick, data FROM presets WHERE id=?", (preset_id,)
            ).fetchone()
            return (
                {"id": row["id"], "name": row["name"], "quick": row["quick"], "data": json.loads(row["data"])}
                if row
                else None
            )

    def save_preset(self, name: str, quick: str, data: dict, preset_id: Optional[int] = None) -> int:
        with self._lock:
            if preset_id is None:
                cur = self._db.execute(
                    "INSERT INTO presets(name,quick,data) VALUES(?,?,?)",
                    (name, quick, json.dumps(data)),
                )
                new_id = int(cur.lastrowid)
            else:
                self._db.execute(
                    "UPDATE presets SET name=?, quick=?, data=? WHERE id=?",
                    (name, quick, json.dumps(data), preset_id),
                )
                new_id = preset_id
            self._db.commit()
            return new_id

    def delete_preset(self, preset_id: int) -> None:
        with self._lock:
            self._db.execute("DELETE FROM presets WHERE id=?", (preset_id,))
            self._db.commit()

    def upsert_palette(self, data: dict) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO palettes(id,name,data) VALUES(?,?,?)",
                (data["id"], data["name"], json.dumps(data)),
            )
            self._db.commit()

    def delete_palette(self, palette_id: str) -> None:
        with self._lock:
            self._db.execute("DELETE FROM palettes WHERE id=?", (palette_id,))
            self._db.commit()

    def list_palettes(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT data FROM palettes ORDER BY name").fetchall()
            return [json.loads(r["data"]) for r in rows]

    def export_all(self) -> dict:
        with self._lock:
            return {
                "schema_version": SCHEMA_VERSION,
                "settings": self.all_settings(),
                "outputs": self.list_outputs(),
                "segments": {
                    oid: self.get_segments(oid) for oid in [o["id"] for o in self.list_outputs()]
                },
                "presets": self.list_presets(),
                "palettes": self.list_palettes(),
                "users": self.list_users_full(),
            }

    def import_all(self, data: dict) -> None:
        if not isinstance(data, dict) or "outputs" not in data:
            raise ValueError("invalid backup file")
        with self._lock:
            self._db.execute("DELETE FROM outputs")
            self._db.execute("DELETE FROM segments")
            self._db.execute("DELETE FROM presets")
            self._db.execute("DELETE FROM palettes")
            self._db.execute("DELETE FROM settings")
            self._db.execute("DELETE FROM users")
            for key, value in (data.get("settings") or {}).items():
                self._db.execute("INSERT INTO settings(key,value) VALUES(?,?)", (key, json.dumps(value)))
            for o in data.get("outputs") or []:
                self._db.execute(
                    "INSERT INTO outputs(id,data) VALUES(?,?)", (o["id"], json.dumps(o))
                )
            for oid, segs in (data.get("segments") or {}).items():
                for s in segs:
                    self._db.execute(
                        "INSERT INTO segments(output_id,data) VALUES(?,?)", (oid, json.dumps(s))
                    )
            for p in data.get("presets") or []:
                self._db.execute(
                    "INSERT INTO presets(id,name,quick,data) VALUES(?,?,?,?)",
                    (p.get("id"), p.get("name", "Preset"), p.get("quick", ""), json.dumps(p.get("data", {}))),
                )
            for p in data.get("palettes") or []:
                self._db.execute(
                    "INSERT INTO palettes(id,name,data) VALUES(?,?,?)",
                    (p["id"], p.get("name", p["id"]), json.dumps(p)),
                )
            for u in data.get("users") or []:
                self._db.execute(
                    "INSERT INTO users(username,password_hash,role,enabled,created,theme) VALUES(?,?,?,?,?,?)",
                    (u["username"], u["password_hash"], u.get("role", "user"), 1 if u.get("enabled", True) else 0, u.get("created", time.time()), u.get("theme", "dark")),
                )
            self._db.commit()
            self._bootstrap_admin()
