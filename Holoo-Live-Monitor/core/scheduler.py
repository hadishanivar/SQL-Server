"""زمان‌بند ساده برای اجرای دوره‌ای وظایف (مثلاً poll تغییرات).

با threading کار می‌کند و با stop() تمیز بسته می‌شود؛
در GUI اصلی هرگز مستقیماً blocking نمی‌شود.
"""
from __future__ import annotations

from threading import Event, Thread
from typing import Callable


class Scheduler:
    """اجرای یک تابع هر `interval_seconds` ثانیه در یک thread پس‌زمینه."""

    def __init__(self) -> None:
        self._thread: Thread | None = None
        self._stop_event = Event()
        self._running = False

    @property
    def running(self) -> bool:
        return self._running

    def start(self, interval_seconds: float, task: Callable[[], None]) -> None:
        if self._running:
            raise RuntimeError("زمان‌بند از قبل در حال اجراست.")
        if interval_seconds <= 0:
            raise ValueError("بازهٔ زمانی باید بزرگ‌تر از صفر باشد.")

        self._stop_event.clear()

        def loop() -> None:
            while not self._stop_event.is_set():
                try:
                    task()
                except Exception:
                    # خطای وظیفه نباید زمان‌بند را بکشد؛ در مراحل بعدی
                    # به event_manager EVENT_MONITOR_STATUS گزارش می‌شود.
                    pass
                self._stop_event.wait(interval_seconds)

        self._thread = Thread(target=loop, name="monitor-scheduler", daemon=True)
        self._running = True
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None
        self._running = False
