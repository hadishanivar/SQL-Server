"""ضبط عملیات هلو.

1. «شروع ضبط عملیات» + نام عملیات
2. اجرای عملیات در هلو
3. پایان ضبط → جمع‌آوری تغییرات → ساخت فایل MD

نمایش زنده فقط آخرین تغییر هر فیلد را نشان می‌دهد؛ رویدادهای خام برای
مستندات نگهداری می‌شوند.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from core import event_manager as ev
from monitoring.event_reader import (
    TABLE_SCHEMA_OPERATIONS,
    ChangeEvent,
    is_schema_operation,
    latest_column_changes,
)
from recorder.operation_capture import OperationRecorder


def _display_value(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, dict):
        return ", ".join(f"{key}={value[key]}" for key in sorted(value))
    return str(value)


class OperationRecorderFrame(ttk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        recorder: OperationRecorder,
        events: ev.EventManager,
        on_finish: Any = None,
    ) -> None:
        super().__init__(parent, padding=8)
        self.recorder = recorder
        self.events = events
        self.on_finish = on_finish
        # Raw events remain in OperationRecorder/SessionStore for the audit
        # document.  This list is only what the user sees in this frame.
        self._display_events: list[ChangeEvent] = []

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text="ضبط عملیات هلو", font=("", 11, "bold")).pack(anchor="e")

        form = ttk.Frame(self)
        form.pack(fill="x", pady=8)
        ttk.Label(form, text="نام عملیات:").pack(side="right", padx=(8, 4))
        self.name_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.name_var, width=40).pack(side="right", padx=4)
        self.start_btn = ttk.Button(form, text="شروع ضبط", command=self.start_recording)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(form, text="پایان ضبط", command=self.stop_recording, state="disabled")
        self.stop_btn.pack(side="left", padx=4)
        self.clear_btn = ttk.Button(form, text="پاک کردن نمایش", command=self.clear_display)
        self.clear_btn.pack(side="left", padx=4)

        status_row = ttk.Frame(self)
        status_row.pack(fill="x", pady=4)
        self.status_label = ttk.Label(status_row, text="آماده", font=("", 10, "bold"))
        self.status_label.pack(side="right", padx=8)
        self.counter_label = ttk.Label(status_row, text="رویداد: ۰ | جدول: ۰ | مشکوک: ۰")
        self.counter_label.pack(side="right", padx=8)

        ttk.Label(
            self,
            text="در فهرست زیر فقط آخرین مقدار هر فیلد نمایش داده می‌شود؛ پاک کردن نمایش، ضبط خام و دیتابیس را حذف نمی‌کند.",
            foreground="#667085",
        ).pack(anchor="e", pady=(0, 4))

        columns = ("time", "table", "operation", "key", "changed", "values")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=14)
        for column, title, width in (
            ("time", "زمان", 155),
            ("table", "جدول", 130),
            ("operation", "عملیات", 75),
            ("key", "کلید رکورد", 150),
            ("changed", "ستون تغییرکرده", 130),
            ("values", "مقدار قبل → بعد", 220),
        ):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, anchor="e")
        self.tree.pack(fill="both", expand=True)

        events.subscribe(ev.EVENT_RECORDING_PROGRESS, self._on_progress)
        events.subscribe(ev.EVENT_CHANGE_DETECTED, self._on_change)
        events.subscribe(ev.EVENT_SCHEMA_CHANGE_DETECTED, self._on_change)
        events.subscribe(
            ev.EVENT_CHANGE_DISPLAY_CLEARED,
            lambda message: self._clear_display_local(),
        )

    def start_recording(self) -> None:
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("نام عملیات", "نام عملیات را وارد کنید؛ مثلاً «ثبت فاکتور فروش».")
            return
        try:
            self.recorder.start(name)
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))
            return
        # A new recording starts a new display, but does not delete old SQL
        # values or the previous recording's stored raw events.
        self._display_events = []
        self._render_changes()
        self.status_label.configure(text=f"در حال ضبط: {name}", foreground="green")
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.name_var.set(name)

    def stop_recording(self) -> None:
        try:
            summary = self.recorder.stop()
        except Exception as exc:
            messagebox.showerror("خطا", str(exc))
            return
        self.status_label.configure(text="پایان ضبط — در حال ساخت مستندات…", foreground="black")
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if self.on_finish is not None:
            self.on_finish(summary)

    def _clear_display_local(self) -> None:
        self._display_events = []
        self._render_changes()

    def clear_display(self) -> None:
        """Clear only visible rows in both views; raw data stays intact."""
        self._clear_display_local()
        self.status_label.configure(
            text="نمایش پاک شد؛ ضبط خام و دیتابیس تغییر نکردند.",
            foreground="black",
        )
        self.events.publish(ev.EVENT_CHANGE_DISPLAY_CLEARED, {})

    def _on_progress(self, message: dict[str, Any]) -> None:
        self.counter_label.configure(
            text=f"رویداد: {message.get('events', 0)} | "
            f"جدول: {message.get('tables', 0)} | "
            f"مشکوک: {message.get('suspicious', 0)}"
        )

    def _on_change(self, message: dict[str, Any]) -> None:
        if not self.recorder.is_recording:
            return
        raw_event = message.get("event", message)
        event = raw_event if isinstance(raw_event, ChangeEvent) else ChangeEvent.from_dict(raw_event)
        self._display_events.append(event)
        self._render_changes()

    def _render_changes(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        for event, change in latest_column_changes(self._display_events):
            if event.operation in TABLE_SCHEMA_OPERATIONS:
                key = event.table
                changed_object = "table"
            elif is_schema_operation(event.operation):
                key = "—"
                changed_object = change.column
            else:
                key = event.key_display
                changed_object = change.column
            self.tree.insert("", 0, values=(
                event.detected_at,
                event.table,
                event.operation,
                key,
                changed_object,
                f"{_display_value(change.old)} → {_display_value(change.new)}",
            ))
