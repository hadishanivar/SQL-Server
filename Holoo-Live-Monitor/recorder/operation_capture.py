"""ضبط عملیات (Operation Recorder) — جریان استفاده طبق طرح:

1. «شروع ضبط عملیات» + نام عملیات (مثلاً «ثبت فاکتور فروش»)
2. کاربر عملیات را در هلو انجام می‌دهد
3. رویدادهای تشخیص‌داده‌شده در بازهٔ ضبط جمع‌آوری می‌شوند
4. «پایان ضبط» → تحلیل → ساخت فایل MD

تغییرات نامرتبط به‌عنوان «رویداد مشکوک» نشان داده می‌شوند
(کار در correlation_engine) و بدون شواهد کافی به عملیات نسبت داده نمی‌شوند.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from core import event_manager as ev
from monitoring.event_reader import ChangeEvent
from recorder.session_manager import SessionStore


@dataclass
class RecordingSummary:
    session_id: int
    name: str
    operation: str
    started_at: str
    ended_at: str
    event_count: int
    suspicious_count: int
    tables: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "name": self.name,
            "operation": self.operation,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "event_count": self.event_count,
            "suspicious_count": self.suspicious_count,
            "tables": self.tables,
        }


class OperationRecorder:
    """هم‌روند با رویدادهای تغییر؛ فقط در بازهٔ ضبط رویدادها را نگه می‌دارد."""

    def __init__(self, store: SessionStore, events: ev.EventManager) -> None:
        self.store = store
        self.events = events
        self._current_session: dict[str, Any] | None = None
        self._captured: list[ChangeEvent] = []
        self._suspicious: list[ChangeEvent] = []
        events.subscribe(ev.EVENT_CHANGE_DETECTED, self._on_change)
        events.subscribe(ev.EVENT_SCHEMA_CHANGE_DETECTED, self._on_change)

    # --- وضعیت --------------------------------------------------------------
    @property
    def is_recording(self) -> bool:
        return self._current_session is not None

    @property
    def current_session(self) -> dict[str, Any] | None:
        return self._current_session

    @property
    def captured_events(self) -> list[ChangeEvent]:
        return list(self._captured)

    @property
    def suspicious_events(self) -> list[ChangeEvent]:
        return list(self._suspicious)

    def counters(self) -> dict[str, int]:
        tables = {e.table for e in self._captured} | {e.table for e in self._suspicious}
        return {
            "events": len(self._captured) + len(self._suspicious),
            "tables": len(tables),
            "suspicious": len(self._suspicious),
        }

    # --- چرخهٔ ضبط ----------------------------------------------------------
    def start(self, operation_name: str, display_name: str = "") -> int:
        if self.is_recording:
            raise RuntimeError("یک ضبط دیگر در جریان است؛ ابتدا آن را پایان دهید.")
        session_id = self.store.start_session(display_name or operation_name, operation_name)
        self._current_session = self.store.get_session(session_id)
        self._captured = []
        self._suspicious = []
        self.events.publish(
            ev.EVENT_RECORDING_STARTED,
            {"session_id": session_id, "operation": operation_name},
        )
        return session_id

    def stop(self, notes: str = "") -> RecordingSummary:
        if not self.is_recording or self._current_session is None:
            raise RuntimeError("هیچ ضبطی در جریان نیست.")
        session_id = int(self._current_session["id"])
        session = self.store.finish_session(session_id, notes)
        all_events = self._captured + self._suspicious
        tables = sorted({e.table for e in all_events})
        summary = RecordingSummary(
            session_id=session_id,
            name=session["name"],
            operation=session["operation"],
            started_at=session["started_at"],
            ended_at=session["ended_at"] or _now(),
            event_count=len(all_events),
            suspicious_count=len(self._suspicious),
            tables=tables,
        )
        self._current_session = None
        self.events.publish(ev.EVENT_RECORDING_STOPPED, summary.to_dict())
        return summary

    # --- دریافت رویداد -------------------------------------------------------
    def _on_change(self, message: dict[str, Any]) -> None:
        if not self.is_recording or self._current_session is None:
            return
        event = ChangeEvent.from_dict(message.get("event", message))
        session_id = int(self._current_session["id"])
        # طبقه‌بندی مشکوک/مرتبط در correlation_engine هنگام تحلیل انجام می‌شود؛
        # اینجا فقط با امکان علامت‌گذاری اولیه ذخیره می‌کنیم.
        suspicious = bool(message.get("suspicious", False))
        self.store.add_event(session_id, event.to_json(), suspicious=suspicious)
        if suspicious:
            self._suspicious.append(event)
        else:
            self._captured.append(event)
        self.events.publish(
            ev.EVENT_RECORDING_PROGRESS,
            {"session_id": session_id, **self.counters()},
        )

    def ingest(self, event: ChangeEvent, suspicious: bool = False) -> None:
        """تزریق مستقیم رویداد (برای تست و حالت دستی بدون مانیتور زنده)."""
        self._on_change({"event": event.to_dict(), "suspicious": suspicious})


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
