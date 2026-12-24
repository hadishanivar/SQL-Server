"""مدیریت نشست‌های ضبط عملیات — ذخیره در storage/sessions.db (SQLite).

طبق طرح، تاریخچهٔ خام در پایگاه داخلی برنامه محافظت می‌شود؛
خروجی Markdown جداگانه و قابل حذف/پوشاندن است.

این ماژول کاملاً عملیاتی است و با db_path موقت در تست‌ها قابل آزمایش.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import SESSIONS_DB

STATUS_RECORDING = "recording"
STATUS_STOPPED = "stopped"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    operation   TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    status      TEXT NOT NULL,
    notes       TEXT
);
CREATE TABLE IF NOT EXISTS session_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES sessions(id),
    seq         INTEGER NOT NULL,
    event_json  TEXT NOT NULL,
    suspicious  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_session_events_session
    ON session_events(session_id, seq);
"""


class SessionStore:
    """ذخیره/بازیابی نشست‌ها و رویدادهای ضبط‌شده."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else SESSIONS_DB
        if self.db_path.parent:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # --- نشست‌ها ------------------------------------------------------------
    def start_session(self, name: str, operation: str) -> int:
        if not operation.strip():
            raise ValueError("نام عملیات را وارد کنید.")
        cursor = self._conn.execute(
            "INSERT INTO sessions (name, operation, started_at, status) VALUES (?, ?, ?, ?)",
            (name.strip(), operation.strip(), _now(), STATUS_RECORDING),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def finish_session(self, session_id: int, notes: str = "") -> dict[str, Any]:
        ended = _now()
        self._conn.execute(
            "UPDATE sessions SET status = ?, ended_at = ?, notes = ? WHERE id = ?",
            (STATUS_STOPPED, ended, notes, session_id),
        )
        self._conn.commit()
        session = self.get_session(session_id)
        if session is None:
            raise ValueError(f"نشست {session_id} پیدا نشد.")
        return session

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_sessions(self) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM sessions ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def recording_session(self) -> dict[str, Any] | None:
        """نشستی که هم‌اکنون در حال ضبط است (در صورت وجود)."""
        row = self._conn.execute(
            "SELECT * FROM sessions WHERE status = ? ORDER BY id DESC LIMIT 1",
            (STATUS_RECORDING,),
        ).fetchone()
        return dict(row) if row else None

    # --- رویدادها -----------------------------------------------------------
    def add_event(self, session_id: int, event_json: str, suspicious: bool = False) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM session_events WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        cursor = self._conn.execute(
            "INSERT INTO session_events (session_id, seq, event_json, suspicious) VALUES (?, ?, ?, ?)",
            (session_id, row["next_seq"], event_json, 1 if suspicious else 0),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def events(self, session_id: int) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT seq, event_json, suspicious FROM session_events "
            "WHERE session_id = ? ORDER BY seq",
            (session_id,),
        ).fetchall()
        return [
            {"seq": r["seq"], "suspicious": bool(r["suspicious"]), "event": r["event_json"]}
            for r in rows
        ]

    def event_count(self, session_id: int) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM session_events WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return int(row["n"])

    def close(self) -> None:
        self._conn.close()


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
