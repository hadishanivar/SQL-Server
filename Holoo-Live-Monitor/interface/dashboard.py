"""داشبورد اصلی — ترکیب چهار صفحهٔ برنامه در یک پنجرهٔ دسکتاپ.

Live Monitor | Operation Recorder | Database Explorer | Documentation Viewer
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from core import event_manager as ev
from core.config import ConnectionConfig, ensure_directories
from interface.database_explorer import DatabaseExplorerFrame
from interface.documentation_viewer import DocumentationViewerFrame
from interface.live_changes import LiveChangesFrame
from interface.operation_recorder import OperationRecorderFrame
from recorder.operation_capture import OperationRecorder


class Dashboard(tk.Tk):
    def __init__(self, config: ConnectionConfig | None = None) -> None:
        super().__init__()
        ensure_directories()
        self.title("Holoo Live SQL Monitor — مانیتور زندهٔ دیتابیس هلو")
        self.geometry("1080x700")
        self.minsize(900, 560)

        self.config_obj = config or ConnectionConfig()
        self.events = ev.EventManager()

        # موتور مانیتور (اتصال واقعی پس از مرحلهٔ اتصال)
        from core.monitor_engine import MonitorEngine

        self.engine = MonitorEngine(self.config_obj, self.events)

        # ذخیره‌ساز نشست‌ها + ضبط‌کنندهٔ عملیات
        from recorder.session_manager import SessionStore

        self.store = SessionStore()
        self.recorder = OperationRecorder(self.store, self.events)

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=6, pady=6)

        self.live_tab = LiveChangesFrame(notebook, self.engine, self.events)
        self.recorder_tab = OperationRecorderFrame(
            notebook, self.recorder, self.events, on_finish=self._on_recording_finished
        )
        self.explorer_tab = DatabaseExplorerFrame(notebook, self.config_obj, self.events)
        self.docs_tab = DocumentationViewerFrame(
            notebook, on_generate_database=self._generate_database_docs
        )
        self.events.subscribe(ev.EVENT_DB_CONNECTED, self._on_explorer_connected)

        notebook.add(self.recorder_tab, text="ضبط عملیات")
        notebook.add(self.live_tab, text="تغییرات زنده")
        notebook.add(self.explorer_tab, text="کاوشگر دیتابیس")
        notebook.add(self.docs_tab, text="مستندات")

        status = ttk.Label(self, anchor="e", relief="groove", padding=(8, 3))
        status.pack(fill="x", side="bottom")
        status.configure(text=" آماده — دیتابیس هلو فقط‌خواندنی است؛ هیچ تغییری اعمال نمی‌شود.")
        self.status_bar = status

    def _on_explorer_connected(self, message: dict[str, Any]) -> None:
        """Use the explorer's successful read-only connection for Live Monitor."""
        if message.get("source") != "explorer":
            return
        inspector = self.explorer_tab.inspector
        if inspector is None:
            return
        self.engine.attach_inspector(
            config=self.explorer_tab._collect_config(),
            inspector=inspector,
            schema=self.explorer_tab.last_schema,
            server_info=message,
        )
        self.status_bar.configure(
            text="اتصال برای مانیتور آماده است؛ حالا «شروع مانیتور» را بزنید."
        )

    # --- رویدادهای پس از پایان ضبط ------------------------------------------
    def _on_recording_finished(self, summary: Any) -> None:
        """پایان ضبط → تحلیل → ساخت فایل MD (طبق طرح: مرحله ۴)."""
        from documentation.operation_documenter import save_document
        from recorder.correlation_engine import (
            CorrelationContext,
            partition_events,
        )
        from recorder.operation_analyzer import analyze

        events = self.recorder.captured_events + self.recorder.suspicious_events
        context = CorrelationContext.from_events(
            started_at=summary.started_at,
            ended_at=summary.ended_at,
            events=events,
        )
        related, suspicious, scores = partition_events(events, context)
        analysis = analyze(summary.operation, related, suspicious, scores)

        session = self.store.get_session(summary.session_id) or {}
        try:
            path = save_document(session, analysis, mask=False)
        except Exception as exc:
            messagebox.showerror("ساخت مستندات", f"خطا در ذخیرهٔ مستندات: {exc}")
            return
        self.events.publish(
            ev.EVENT_DOCUMENT_READY,
            {"path": str(path), "session_id": summary.session_id},
        )
        self.status_bar.configure(
            text=f" مستندات ساخته شد: {path.name} — "
                 f"{summary.event_count} رویداد ({summary.suspicious_count} مشکوک)"
        )
        self.docs_tab.refresh()
        messagebox.showinfo(
            "پایان ضبط",
            f"فایل مستندات ساخته شد:\n{path}\n\n"
            f"رویدادها: {summary.event_count} | مشکوک: {summary.suspicious_count}\n"
            "وضعیت سند: نیازمند بررسی شما (طبق اصل اطمینان)",
        )

    def _generate_database_docs(self) -> None:
        """تولید database-full-documentation.md از آخرین بازرسی انجام‌شده."""
        schema = getattr(self.explorer_tab, "last_schema", None)
        if schema is None:
            messagebox.showinfo(
                "مستندات ساختار",
                "ابتدا در «کاوشگر دیتابیس» اتصال و بازرسی را انجام دهید.",
            )
            return
        from documentation.database_documenter import save_documents

        saved = save_documents(schema)
        self.status_bar.configure(
            text=f" مستندات ساختار ذخیره شد: {', '.join(p.name for p in saved)}"
        )
        self.docs_tab.refresh()

    def _on_close(self) -> None:
        try:
            self.engine.close()
            self.explorer_tab.close()
            self.store.close()
        finally:
            self.destroy()


def run(config: ConnectionConfig | None = None) -> None:
    Dashboard(config).mainloop()
