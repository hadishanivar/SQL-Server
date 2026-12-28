"""رویدادخانه (Event Bus) — ارتباط بین موتور مانیتور، ضبط‌کننده و رابط گرافیکی.

این ماژول هیچ وابستگی به UI یا دیتابیس ندارد تا در تست‌ها قابل استفاده باشد.
"""
from __future__ import annotations

from threading import RLock
from typing import Any, Callable

# --- انواع رویدادهای پروژه -------------------------------------------------
EVENT_DB_CONNECTED = "db_connected"
EVENT_DB_ERROR = "db_error"
EVENT_MONITOR_STARTED = "monitor_started"
EVENT_MONITOR_STOPPED = "monitor_stopped"
EVENT_MONITOR_STATUS = "monitor_status"
EVENT_CHANGE_DETECTED = "change_detected"
EVENT_SCHEMA_CHANGE_DETECTED = "schema_change_detected"
EVENT_CHANGE_DISPLAY_CLEARED = "change_display_cleared"
EVENT_RECORDING_STARTED = "recording_started"
EVENT_RECORDING_STOPPED = "recording_stopped"
EVENT_RECORDING_PROGRESS = "recording_progress"
EVENT_DOCUMENT_READY = "document_ready"

# رویدادهای عمومی برای گوش دادن به همهٔ رویدادها
EVENT_ALL = "*"

Listener = Callable[[dict[str, Any]], None]


class EventManager:
    """سیستم publish/subscribe هم‌روند و ساده."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._listeners: dict[str, list[Listener]] = {}

    def subscribe(self, event_type: str, listener: Listener) -> Callable[[], None]:
        """عضویت در رویداد؛ تابع بازگشتی برای لغو عضویت برمی‌گرداند."""
        with self._lock:
            self._listeners.setdefault(event_type, []).append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners.get(event_type, []):
                    self._listeners[event_type].remove(listener)

        return unsubscribe

    def publish(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        """ارسال رویداد به همهٔ شنوندگان (شامل شنوندگان EVENT_ALL)."""
        message = dict(payload or {})
        message.setdefault("type", event_type)
        with self._lock:
            listeners = list(self._listeners.get(event_type, []))
            listeners += list(self._listeners.get(EVENT_ALL, []))
        for listener in listeners:
            try:
                listener(message)
            except Exception:  # خطای یک شنونده نباید بقیه را متوقف کند
                continue

    def clear(self) -> None:
        with self._lock:
            self._listeners.clear()
