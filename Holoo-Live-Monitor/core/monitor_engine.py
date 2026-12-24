"""موتور مانیتورینگ — هماهنگ‌کنندهٔ اتصال، بازرسی و تشخیص تغییرات.

چرخهٔ عمر:
    engine = MonitorEngine(config, event_bus)
    engine.connect()      # اتصال فقط‌خواندنی + بازرسی اولیه (فعال)
    engine.start()        # شروع تشخیص تغییرات (پس از انتخاب موتور تشخیص — مرحله ۴ طرح)
    engine.stop()

اتصال واقعی به دیتابیس هلو پس از دریافت خروجی SSMS و تکمیل
database/schema_reader فعال می‌شود؛ تا آن زمان connect() با
داده‌های نمونه/ساختاری قابل آزمایش است.
"""
from __future__ import annotations

from typing import Any

from core import event_manager as ev
from core.config import ConnectionConfig
from core.scheduler import Scheduler
from database.connection import connection_string, probe_server
from database.inspector import Inspector


class MonitorEngine:
    """قلب برنامه: اتصال، بازرسی و چرخهٔ تشخیص تغییرات."""

    def __init__(self, config: ConnectionConfig, events: ev.EventManager) -> None:
        self.config = config
        self.events = events
        self.scheduler = Scheduler()
        self.inspector: Inspector | None = None
        self.server_info: dict[str, Any] | None = None
        self.connected = False
        self._poll_strategy = None  # ChangeDetectionStrategy — مرحله ۴ طرح

    # --- اتصال -------------------------------------------------------------
    def test_connection(self) -> dict[str, Any]:
        """تست اتصال بدون تغییر هیچ چیزی؛ اطلاعات سرور و دیتابیس‌ها را برمی‌گرداند."""
        try:
            self.config.validate()
            info = probe_server(self.config)
            self.events.publish(ev.EVENT_DB_CONNECTED, info)
            return info
        except Exception as exc:
            self.events.publish(ev.EVENT_DB_ERROR, {"error": str(exc)})
            raise

    def connect(self, database: str | None = None) -> dict[str, Any]:
        """اتصال پایدار به دیتابیس و ساخت Inspector برای بازرسی ساختار."""
        info = self.test_connection()
        target = database or self.config.database
        self.inspector = Inspector(self.config, target)
        self.server_info = info
        self.connected = True
        return info

    # --- چرخهٔ مانیتورینگ ---------------------------------------------------
    def start(self, interval_seconds: float = 5.0) -> None:
        if not self.connected or self.inspector is None:
            raise RuntimeError("ابتدا اتصال را برقرار کنید (connect).")
        if self._poll_strategy is None:
            # صادقانه: موتور تشخیص تغییر هنوز انتخاب نشده (مرحله ۴ طرح).
            self.events.publish(
                ev.EVENT_MONITOR_STATUS,
                {
                    "status": "waiting_strategy",
                    "message": (
                        "موتور تشخیص تغییر هنوز انتخاب نشده است؛ "
                        "تا انتخاب CDC یا Trigger، مانیتور زنده فعال نمی‌شود."
                    ),
                },
            )
            return
        if not self.scheduler.running:
            self.scheduler.start(interval_seconds, self._poll_once)
        self.events.publish(ev.EVENT_MONITOR_STARTED, {"interval": interval_seconds})

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.stop()
            self.events.publish(ev.EVENT_MONITOR_STOPPED, {})

    def _poll_once(self) -> None:
        if self._poll_strategy is None:
            return
        for change in self._poll_strategy.poll():
            self.events.publish(ev.EVENT_CHANGE_DETECTED, change.to_dict())

    def status(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "monitoring": self.scheduler.running,
            "strategy": getattr(self._poll_strategy, "name", None),
            "server": (self.server_info or {}).get("serverName"),
        }

    def close(self) -> None:
        self.stop()
        if self.inspector is not None:
            self.inspector.close()
            self.inspector = None
        self.connected = False
