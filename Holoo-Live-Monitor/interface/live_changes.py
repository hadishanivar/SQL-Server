"""صفحهٔ تغییرات زنده؛ فقط آخرین مقدار هر ستون تغییرکرده نمایش داده می‌شود."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from core import event_manager as ev
from monitoring.event_reader import ChangeEvent, latest_column_changes


def _display_value(value: Any) -> str:
    return "NULL" if value is None else str(value)


class LiveChangesFrame(ttk.Frame):
    def __init__(self, parent: tk.Misc, engine: Any, events: ev.EventManager) -> None:
        super().__init__(parent, padding=8)
        self.engine = engine
        self.events = events
        # This list belongs only to the live view.  Clearing it never touches
        # OperationRecorder, SessionStore, or the SQL Server database.
        self._display_events: list[ChangeEvent] = []

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="تغییرات زندهٔ دیتابیس", font=("", 11, "bold")).pack(side="right")
        self.start_btn = ttk.Button(toolbar, text="شروع مانیتور", command=self.start_monitor)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(toolbar, text="توقف", command=self.stop_monitor, state="disabled")
        self.stop_btn.pack(side="left", padx=4)
        self.clear_btn = ttk.Button(toolbar, text="پاک کردن نمایش", command=self.clear_display)
        self.clear_btn.pack(side="left", padx=4)
        self.status = ttk.Label(toolbar, text="متصل نشده")
        self.status.pack(side="left", padx=12)

        ttk.Label(
            self,
            text="فقط آخرین تغییر هر فیلد و رکورد نشان داده می‌شود؛ پاک کردن نمایش، دیتابیس را حذف نمی‌کند.",
            foreground="#667085",
        ).pack(anchor="e", pady=(4, 6))

        columns = ("time", "table", "operation", "key", "changed", "values", "source")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=18)
        headings = {
            "time": "زمان",
            "table": "جدول",
            "operation": "عملیات",
            "key": "کلید رکورد",
            "changed": "ستون تغییرکرده",
            "values": "مقدار قبل → بعد",
            "source": "منبع",
        }
        widths = {
            "time": 150,
            "table": 130,
            "operation": 75,
            "key": 150,
            "changed": 130,
            "values": 220,
            "source": 70,
        }
        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], anchor="e")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")

        events.subscribe(ev.EVENT_CHANGE_DETECTED, self._on_change)
        events.subscribe(
            ev.EVENT_CHANGE_DISPLAY_CLEARED,
            lambda message: self._clear_display_local(),
        )
        events.subscribe(ev.EVENT_MONITOR_STATUS, self._on_status)
        events.subscribe(ev.EVENT_MONITOR_STARTED, lambda message: self._set_running(True))
        events.subscribe(ev.EVENT_MONITOR_STOPPED, lambda message: self._set_running(False))

    def _on_change(self, message: dict[str, Any]) -> None:
        raw_event = message.get("event", message)
        event = raw_event if isinstance(raw_event, ChangeEvent) else ChangeEvent.from_dict(raw_event)
        self._display_events.append(event)
        self._render_changes()

    def _render_changes(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        # One row per changed field, with old/new values.  Events which only
        # describe a table operation but contain no column changes are omitted.
        for event, change in latest_column_changes(self._display_events):
            self.tree.insert("", 0, values=(
                event.detected_at,
                event.table,
                event.operation,
                event.key_display,
                change.column,
                f"{_display_value(change.old)} → {_display_value(change.new)}",
                event.source,
            ))

    def _clear_display_local(self) -> None:
        self._display_events.clear()
        for item in self.tree.get_children():
            self.tree.delete(item)

    def clear_display(self) -> None:
        """Clear only display history in both views, never recorded SQL data."""
        self._clear_display_local()
        self.status.configure(text="نمایش پاک شد؛ رویدادهای ضبط‌شده و دیتابیس تغییر نکردند.")
        self.events.publish(ev.EVENT_CHANGE_DISPLAY_CLEARED, {})

    def _on_status(self, message: dict[str, Any]) -> None:
        self.status.configure(text=message.get("message", message.get("status", "")))

    def _set_running(self, running: bool) -> None:
        self.start_btn.configure(state="disabled" if running else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")
        self.status.configure(text="مانیتور فعال است" if running else "متوقف شد")

    def start_monitor(self) -> None:
        try:
            self.engine.start()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))

    def stop_monitor(self) -> None:
        self.engine.stop()
