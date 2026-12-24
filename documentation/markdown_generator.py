"""Small Markdown building blocks shared by all document generators.

The output style follows the fixed Holoo Live SQL Monitor standard:
YAML front matter, numbered sections, pipe-safe tables, and fenced SQL
blocks — so the generated files stay machine-parseable for AI tooling.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Iterable, Sequence

EM_DASH = "—"


def cell(value: Any, header: str | None = None) -> str:
    """Render a single value as a Markdown table cell (unescaped)."""
    if value is None:
        return EM_DASH
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<binary {len(value)} bytes>"
    text = str(value)
    if header and header.startswith("RowCount"):
        try:
            return f"{int(text):,}"
        except (TypeError, ValueError):
            pass
    # Collapse newlines/repeated spaces so one value never breaks the row.
    return " ".join(text.split())


def escape_cell(text: str) -> str:
    """Escape a rendered value for safe placement inside ``| ... |``."""
    return text.replace("\\", "\\\\").replace("|", "\\|")


def render_table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    """Render a GitHub-style Markdown table from raw row values."""
    header_line = "| " + " | ".join(escape_cell(str(h)) for h in headers) + " |"
    separator = "|" + "|".join("---" for _ in headers) + "|"
    lines = [header_line, separator]
    for row in rows:
        rendered = [escape_cell(cell(value, headers[i] if i < len(headers) else None))
                    for i, value in enumerate(row)]
        lines.append("| " + " | ".join(rendered) + " |")
    return "\n".join(lines)


def front_matter(fields: dict[str, Any]) -> str:
    """Render a YAML front matter block; strings are JSON-quoted (valid YAML)."""
    lines = ["---"]
    for key, value in fields.items():
        if value is None:
            text = '""'
        elif isinstance(value, bool):
            text = "true" if value else "false"
        elif isinstance(value, (int, float)):
            text = str(value)
        else:
            text = json.dumps(str(value), ensure_ascii=False)
        lines.append(f"{key}: {text}")
    lines.append("---")
    return "\n".join(lines)


def fenced_sql(code: str | None) -> str:
    """Wrap SQL source in a fenced code block; ``None`` means unavailable."""
    if not code:
        return "_Definition unavailable (encrypted or no VIEW DEFINITION permission)._"
    return f"```sql\n{code.strip()}\n```"


def details_block(summary: str, content: str) -> str:
    """Fold long content into a ``<details>`` block with a one-line summary."""
    return f"<details>\n<summary>{escape_cell(summary)}</summary>\n\n{content}\n\n</details>"
