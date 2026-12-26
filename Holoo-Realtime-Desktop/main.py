"""Standalone Tkinter entry point for the experimental realtime monitor.

Run manually only after reviewing README.md.  This file does not import or
modify the existing web application or Holoo-Live-Monitor package.
"""
from __future__ import annotations

import queue
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from realtime_monitor import Change, PollingMonitor, TableTarget  # noqa: E402


def _odbc_escape(value: Any) -> str:
    return "{" + str(value).replace("}", "}}") + "}"


def connection_string(config: dict[str, Any]) -> str:
    server = str(config["server"]).strip()
    database = str(config["database"]).strip()
    if not server or not database:
        raise ValueError("Server and database are required.")
    encrypt = "no" if config.get("legacy2008") else "yes"
    parts = [
        f"DRIVER={_odbc_escape(config.get('driver', 'ODBC Driver 17 for SQL Server'))}",
        f"SERVER={_odbc_escape(server)}",
        f"DATABASE={_odbc_escape(database)}",
        f"Encrypt={encrypt}",
        "TrustServerCertificate=yes",
        "Connection Timeout=5",
    ]
    if config.get("auth") == "windows":
        parts.append("Trusted_Connection=yes")
    else:
        parts.extend([
            f"UID={_odbc_escape(config.get('username', ''))}",
            f"PWD={_odbc_escape(config.get('password', ''))}",
        ])
    return ";".join(parts) + ";"


def make_connection_factory(config: dict[str, Any]):
    """Return a factory; pyodbc is imported only when the user runs the monitor."""
    def factory():
        import pyodbc
        return pyodbc.connect(connection_string(config), autocommit=True, timeout=5)
    return factory


def _display_value(value: Any) -> str:
    return "NULL" if value is None else str(value)


class RealtimeDashboard(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Holoo Realtime Desktop — standalone read-only monitor")
        self.geometry("1180x720")
        self.monitor: PollingMonitor | None = None
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.row_ids: dict[tuple[Any, ...], str] = {}
        self.row_counter = 0
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._process_events)

    def _build_ui(self) -> None:
        container = ttk.Frame(self, padding=10)
        container.pack(fill="both", expand=True)
        ttk.Label(
            container,
            text="نسخهٔ جدا و آزمایشی — فقط تغییرات بعد از baseline؛ فقط SELECT",
            font=("", 11, "bold"),
        ).pack(anchor="e")

        form = ttk.Frame(container)
        form.pack(fill="x", pady=8)
        self.server = self._entry(form, 0, "Server / instance / port", 0, 28, "localhost\\SQLEXPRESS")
        self.database = self._entry(form, 0, "Database", 2, 20, "Holoo")
        self.auth = ttk.Combobox(form, values=("sql", "windows"), state="readonly", width=14)
        self.auth.set("sql")
        self.auth.grid(row=1, column=1, sticky="ew", padx=4, pady=3)
        ttk.Label(form, text="Authentication").grid(row=1, column=0, sticky="e", padx=4)
        self.auth.bind("<<ComboboxChanged>>", self._toggle_auth)
        self.driver = self._entry(
            form, 1, "ODBC driver", 3, 28, "ODBC Driver 17 for SQL Server"
        )
        self.username = self._entry(form, 2, "SQL username", 0, 20, "")
        self.password = self._entry(form, 2, "SQL password", 2, 20, "")
        self.password.configure(show="•")
        self.interval = self._entry(form, 3, "Interval (seconds)", 0, 10, "5")
        self.max_rows = self._entry(form, 3, "Safety row limit / table", 2, 10, "500")
        self.legacy2008 = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            form, text="SQL Server 2008 compatibility (Encrypt=no)",
            variable=self.legacy2008,
        ).grid(row=4, column=0, columnspan=4, sticky="w", padx=4, pady=3)

        ttk.Label(form, text="Tables (one schema.table per line)").grid(
            row=5, column=0, sticky="ne", padx=4, pady=4
        )
        self.tables = tk.Text(form, height=4, width=55, wrap="none")
        self.tables.grid(row=5, column=1, columnspan=3, sticky="ew", padx=4, pady=4)
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        actions = ttk.Frame(container)
        actions.pack(fill="x", pady=4)
        self.start_btn = ttk.Button(actions, text="Start new monitor", command=self._start)
        self.start_btn.pack(side="right", padx=4)
        self.stop_btn = ttk.Button(
            actions, text="Stop", command=self._stop, state="disabled"
        )
        self.stop_btn.pack(side="right", padx=4)
        self.clear_btn = ttk.Button(
            actions, text="Clear display only", command=self._clear_display
        )
        self.clear_btn.pack(side="right", padx=4)
        self.status = ttk.Label(actions, text="Not running", foreground="black")
        self.status.pack(side="right", padx=12)

        columns = ("time", "table", "key", "operation", "column", "old", "new")
        self.tree = ttk.Treeview(container, columns=columns, show="headings", height=22)
        headings = {
            "time": "Time", "table": "Table", "key": "Record key",
            "operation": "Operation", "column": "Changed column",
            "old": "Old value", "new": "New value",
        }
        widths = {
            "time": 165, "table": 145, "key": 150, "operation": 85,
            "column": 145, "old": 190, "new": 190,
        }
        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], anchor="w")
        scroll = ttk.Scrollbar(container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self._toggle_auth()

    @staticmethod
    def _entry(
        parent: ttk.Frame, row: int, label: str, column: int, width: int, value: str
    ) -> ttk.Entry:
        ttk.Label(parent, text=label).grid(row=row, column=column, sticky="e", padx=4, pady=3)
        entry = ttk.Entry(parent, width=width)
        entry.insert(0, value)
        entry.grid(row=row, column=column + 1, sticky="ew", padx=4, pady=3)
        return entry

    def _toggle_auth(self, _event: object = None) -> None:
        state = "disabled" if self.auth.get() == "windows" else "normal"
        self.username.configure(state=state)
        self.password.configure(state=state)

    def _config(self) -> dict[str, Any]:
        return {
            "server": self.server.get().strip(),
            "database": self.database.get().strip(),
            "auth": self.auth.get(),
            "username": self.username.get(),
            "password": self.password.get(),
            "driver": self.driver.get().strip(),
            "legacy2008": bool(self.legacy2008.get()),
        }

    def _start(self) -> None:
        if self.monitor is not None and self.monitor.is_running:
            return
        try:
            config = self._config()
            if not config["server"] or not config["database"]:
                raise ValueError("Server and database are required.")
            max_rows = int(self.max_rows.get())
            interval = float(self.interval.get())
            targets = [
                TableTarget.parse(line, max_rows=max_rows)
                for line in self.tables.get("1.0", "end").splitlines()
                if line.strip()
            ]
            if not targets:
                raise ValueError("Enter at least one table as schema.table.")
            self._clear_tree()
            self.monitor = PollingMonitor(
                make_connection_factory(config), targets, interval_seconds=interval,
                on_change=lambda changes: self.events.put(("changes", changes)),
                on_status=lambda status: self.events.put(("status", status)),
                on_error=lambda error: self.events.put(("error", error)),
            )
            self.monitor.start()
        except Exception as exc:
            messagebox.showerror("Start monitor", str(exc))
            return
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status.configure(text="Starting; baseline will be read first", foreground="black")

    def _stop(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.status.configure(text="Stopped; no database changes were made", foreground="black")

    def _clear_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.row_ids.clear()

    def _clear_display(self) -> None:
        if self.monitor is not None:
            self.monitor.clear_display()
        # Discard already queued visual updates from before this click.
        while True:
            try:
                self.events.get_nowait()
            except queue.Empty:
                break
        self._clear_tree()
        self.status.configure(
            text="Display cleared; baseline and SQL Server data are unchanged",
            foreground="black",
        )

    def _render_changes(self, changes: list[Change]) -> None:
        for change in changes:
            identity = change.identity
            previous = self.row_ids.get(identity)
            if previous is not None:
                self.tree.delete(previous)
            self.row_counter += 1
            item = str(self.row_counter)
            self.row_ids[identity] = item
            self.tree.insert("", 0, iid=item, values=(
                change.detected_at,
                change.table_display,
                change.key_display,
                change.operation,
                change.column,
                _display_value(change.old),
                _display_value(change.new),
            ))
        self.status.configure(
            text=f"Monitoring; {len(self.row_ids)} latest changed fields shown",
            foreground="green",
        )

    def _process_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "changes":
                    self._render_changes(payload)
                elif kind == "status":
                    messages = {
                        "initializing": "Reading baseline; existing values are not changes",
                        "running": "Monitoring for new changes",
                        "stopped": "Stopped",
                        "error": "Monitor stopped because of an error",
                    }
                    self.status.configure(
                        text=messages.get(payload, str(payload)),
                        foreground="red" if payload == "error" else "black",
                    )
                elif kind == "error":
                    self.status.configure(text=f"Error: {payload}", foreground="red")
        except queue.Empty:
            pass
        self.after(100, self._process_events)

    def _on_close(self) -> None:
        if self.monitor is not None:
            self.monitor.stop()
        self.destroy()


def main() -> None:
    RealtimeDashboard().mainloop()


if __name__ == "__main__":
    main()
