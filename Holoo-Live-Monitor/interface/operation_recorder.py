"""صفحهٔ ضبط عملیات (Operation Recorder) — جریان استفاده طبق طرح:

1. شروع ضبط + نام عملیات (مثلاً «ثبت فاکتور فروش»)
2. اجرای عملیات در هلو
3. پایان ضبط → جمع‌آوری تغییرات → ساخت فایل MD
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from core import event_manager as ev
from recorder.operation_capture import OperationRecorder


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
        self.on_finish = on_finish

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text="ضبط عملیات هلو", font=("", 11, "bold")).pack(side="right")

        form = ttk.Frame(self)
        form.pack(fill="x", pady=8)
        ttk.Label(form, text="نام عملیات:").pack(side="right", padx=(8, 4))
        self.name_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.name_var, width=40).pack(side="right", padx=4)
        self.start_btn = ttk.Button(form, text="شروع ضبط", command=self.start_recording)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(form, text="پایان ضبط", command=self.stop_recording, state="disabled")
        self.stop_btn.pack(side="left", padx=4)

        status_row = ttk.Frame(self)
        status_row.pack(fill="x", pady=4)
        self.status_label = ttk.Label(status_row, text="آماده", font=("", 10, "bold"))
        self.status_label.pack(side="right", padx=8)
        self.counter_label = ttk.Label(status_row, text="رویداد: ۰ | جدول: ۰ | مشکوک: ۰")
        self.counter_label.pack(side="right", padx=8)

        columns = ("time", "table", "operation", "key")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=14)
        for col, title, width in (
            ("time", "زمان", 170),
            ("table", "جدول", 170),
            ("operation", "عملیات", 90),
            ("key", "کلید رکورد", 220),
        ):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="e")
        self.tree.pack(fill="both", expand=True)

        events.subscribe(ev.EVENT_RECORDING_PROGRESS, self._on_progress)
        events.subscribe(ev.EVENT_CHANGE_DETECTED, self._on_change)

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

    def _on_progress(self, message: dict[str, Any]) -> None:
        self.counter_label.configure(
            text=f"رویداد: {message.get('events', 0)} | "
                 f"جدول: {message.get('tables', 0)} | "
                 f"مشکوک: {message.get('suspicious', 0)}"
        )

    def _on_change(self, message: dict[str, Any]) -> None:
        if not self.recorder.is_recording:
            return
        event = message.get("event", message)
        self.tree.insert("", 0, values=(
            event.get("detected_at", ""),
            event.get("table", ""),
            event.get("operation", ""),
            event.get("key_display", ""),
        ))
