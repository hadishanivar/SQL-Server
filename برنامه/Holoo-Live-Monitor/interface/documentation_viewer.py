"""صفحهٔ مشاهدهٔ مستندات — فهرست فایل‌های MD تولیدشده و پیش‌نمایش."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Any

from core.config import OUTPUT_DATABASE_DIR, OUTPUT_OPERATIONS_DIR, OUTPUT_REPORTS_DIR


class DocumentationViewerFrame(ttk.Frame):
    def __init__(self, parent: tk.Misc, on_generate_database: Any = None) -> None:
        super().__init__(parent, padding=8)
        self.on_generate_database = on_generate_database

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text="مشاهده‌گر مستندات", font=("", 11, "bold")).pack(side="right")
        ttk.Button(header, text="بازخوانی فهرست", command=self.refresh).pack(side="left", padx=4)
        if on_generate_database is not None:
            ttk.Button(
                header, text="تولید مستندات ساختار دیتابیس", command=on_generate_database
            ).pack(side="left", padx=4)

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, pady=6)

        left = ttk.Frame(body)
        self.files = ttk.Treeview(left, columns=("path",), show="tree", height=18)
        self.files.heading("path", text="فایل‌ها")
        self.files.pack(fill="both", expand=True)
        self.files.bind("<<TreeviewSelect>>", self._on_select)
        body.add(left, weight=1)

        right = ttk.Frame(body)
        self.preview = tk.Text(right, wrap="word", state="disabled", font=("Consolas", 10))
        scroll = ttk.Scrollbar(right, orient="vertical", command=self.preview.yview)
        self.preview.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.preview.pack(side="right", fill="both", expand=True)
        body.add(right, weight=3)

        self.refresh()

    def _md_files(self) -> list[Path]:
        files: list[Path] = []
        for directory in (OUTPUT_DATABASE_DIR, OUTPUT_OPERATIONS_DIR, OUTPUT_REPORTS_DIR):
            if directory.exists():
                files.extend(sorted(directory.glob("*.md")))
                archive = directory / "archive"
                if archive.exists():
                    files.extend(sorted(archive.glob("*.md")))
        return files

    def refresh(self) -> None:
        for item in self.files.get_children():
            self.files.delete(item)
        for path in self._md_files():
            self.files.insert("", "end", iid=str(path), text=path.name, values=(str(path),))

    def _on_select(self, _event: object) -> None:
        selection = self.files.selection()
        if not selection:
            return
        path = Path(selection[0])
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            content = "(خواندن فایل ممکن نشد)"
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", content)
        self.preview.configure(state="disabled")
