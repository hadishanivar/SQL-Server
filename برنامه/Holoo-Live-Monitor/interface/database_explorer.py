"""صفحهٔ کاوش دیتابیس (Database Explorer) — اتصال و فهرست جدول‌ها."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any

from core import event_manager as ev
from core.config import ConnectionConfig


class DatabaseExplorerFrame(ttk.Frame):
    def __init__(self, parent: tk.Misc, config: ConnectionConfig, events: ev.EventManager) -> None:
        super().__init__(parent, padding=8)
        self.config = config
        self.events = events
        self.inspector: Any = None
        self.last_report: dict[str, Any] | None = None
        self.last_schema: Any = None

        ttk.Label(self, text="کاوشگر دیتابیس هلو", font=("", 11, "bold")).pack(anchor="e")

        form = ttk.Frame(self)
        form.pack(fill="x", pady=6)
        fields = (
            ("سرور:", "server"),
            ("Instance:", "instance"),
            ("پورت:", "port"),
            ("دیتابیس:", "database"),
        )
        self.vars: dict[str, tk.StringVar] = {}
        for index, (label, key) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=index, column=0, sticky="e", padx=4, pady=2)
            var = tk.StringVar(value=getattr(self.config, key, "") or "")
            self.vars[key] = var
            ttk.Entry(form, textvariable=var, width=32).grid(
                row=index, column=1, sticky="w", padx=4, pady=2
            )

        actions = ttk.Frame(self)
        actions.pack(fill="x", pady=4)
        ttk.Button(actions, text="اتصال و بازرسی", command=self.connect_and_inspect).pack(
            side="right", padx=4
        )
        self.status = ttk.Label(actions, text="اتصال نشده")
        self.status.pack(side="right", padx=12)

        columns = ("table", "rows", "pk", "fks")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=16)
        for col, title, width in (
            ("table", "جدول", 220),
            ("rows", "ردیف‌ها", 90),
            ("pk", "کلید اصلی", 160),
            ("fks", "کلیدهای خارجی", 160),
        ):
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="e")
        self.tree.pack(fill="both", expand=True)

    def _collect_config(self) -> ConnectionConfig:
        return ConnectionConfig(
            server=self.vars["server"].get().strip(),
            instance=self.vars["instance"].get().strip(),
            port=self.vars["port"].get().strip(),
            auth=self.config.auth,
            username=self.config.username,
            password=self.config.password,
            driver=self.config.driver,
            database=self.vars["database"].get().strip(),
            legacy2008=self.config.legacy2008,
        )

    def connect_and_inspect(self) -> None:
        """اتصال فقط‌خواندنی + بازرسی ساختار (بدون هیچ تغییری)."""
        from database.inspector import Inspector
        from database.relationship_reader import build_relationship_map
        from database.schema_reader import build_schema

        config = self._collect_config()
        try:
            config.validate()
            if self.inspector is not None:
                self.inspector.close()
            self.inspector = Inspector(config, config.database or None)
            report = self.inspector.full_report()
        except Exception as exc:
            self.status.configure(text="اتصال ناموفق")
            messagebox.showerror("اتصال ناموفق", str(exc))
            return

        schema = build_schema(report)
        rel = build_relationship_map(
            [
                {"SourceTable": fk.source_table, "TargetTable": fk.target_table}
                for table in schema.tables
                for fk in table.foreign_keys
            ],
            tables=schema.table_names,
        )
        for item in self.tree.get_children():
            self.tree.delete(item)
        for table in schema.tables:
            self.tree.insert("", "end", values=(
                table.full_name,
                table.approximate_row_count if table.approximate_row_count is not None else "—",
                ", ".join(table.primary_key) or "—",
                str(len(table.foreign_keys)),
            ))
        self.status.configure(
            text=f"متصل: {schema.database_name} — {len(schema.tables)} جدول، "
                 f"{len(rel.edges)} رابطه"
        )
        self.last_report = report
        self.last_schema = schema
        self.events.publish(
            ev.EVENT_DB_CONNECTED,
            {"serverName": schema.server_name, "database": schema.database_name, "source": "explorer"},
        )

    def close(self) -> None:
        """Release the explorer-owned read-only connection."""
        if self.inspector is not None:
            self.inspector.close()
            self.inspector = None
