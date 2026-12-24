"""صفحهٔ تغییرات زنده (Live Monitor) — نمایش رویدادهای تشخیص‌داده‌شده."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from core import event_manager as ev


class LiveChangesFrame(ttk.Frame):
    def __init__(self, parent: tk.Misc, engine: Any, events: ev.EventManager) -> None:
        super().__init__(parent, padding=8)
        self.engine = engine

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="تغییرات زندهٔ دیتابیس", font=("", 11, "bold")).pack(side="right")
        self.start_btn = ttk.Button(toolbar, text="شروع مانیتور", command=self.start_monitor)
        self.start_btn.pack(side="left", padx=4)
        self.stop_btn = ttk.Button(toolbar, text="توقف", command=self.stop_monitor, state="disabled")
        self.stop_btn.pack(side="left", padx=4)
        self.status = ttk.Label(toolbar, text="متصل نشده")
        self.status.pack(side="left", padx=12)

        columns = ("time", "table", "operation", "key", "source")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=18)
        headings = {
            "time": "زمان",
            "table": "جدول",
            "operation": "عملیات",
            "key": "کلید رکورد",
            "source": "منبع",
        }
        widths = {"time": 160, "table": 160, "operation": 90, "key": 200, "source": 80}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor="e")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")

        events.subscribe(ev.EVENT_CHANGE_DETECTED, self._on_change)
        events.subscribe(ev.EVENT_MONITOR_STATUS, self._on_status)
        events.subscribe(ev.EVENT_MONITOR_STARTED, lambda m: self._set_running(True))
        events.subscribe(ev.EVENT_MONITOR_STOPPED, lambda m: self._set_running(False))

    def _on_change(self, message: dict[str, Any]) -> None:
        event = message.get("event", message)
        self.tree.insert("", 0, values=(
            event.get("detected_at", ""),
            event.get("table", ""),
            event.get("operation", ""),
            event.get("key_display", ""),
            event.get("source", ""),
        ))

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
