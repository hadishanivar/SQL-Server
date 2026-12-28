"""تولیدکنندهٔ Markdown — قالب‌بندی ثابت مستندات.

استاندارد فایل‌های MD (طبق طرح):
- frontmatter YAML با فیلدهای ثابت project/software/operation/
  database_version/documentation_version/status
- جدول‌ها با escape کردن | و خط جدید
- تمایز بین اطلاعات قطعی، استنباط‌شده و بررسی‌نشده

بدون وابستگی خارجی (فقط کتابخانهٔ استاندارد) تا مستندات همیشه قابل تولید باشند.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Mapping

from core.config import CONFIDENCE_LABELS_FA, DOCUMENTATION_VERSION

# --- frontmatter -------------------------------------------------------------


def frontmatter(fields: Mapping[str, Any]) -> str:
    """ساخت بلوک frontmatter YAML از فیلدهای ثابت."""
    lines = ["---"]
    for key, value in fields.items():
        lines.append(f"{key}: {_yaml_scalar(value)}")
    lines.append("---")
    return "\n".join(lines)


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text == "" or any(ch in text for ch in ":#\"'\n") or text != text.strip():
        escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
        return f'"{escaped}"'
    return text


# --- جدول‌ها -----------------------------------------------------------------


def md_table(headers: Iterable[str], rows: Iterable[Iterable[Any]]) -> str:
    """جدول Markdown با escape کردن کاراکترهای مزاحم."""
    header_list = [str(h) for h in headers]
    lines = [
        "| " + " | ".join(header_list) + " |",
        "|" + "|".join("---" for _ in header_list) + "|",
    ]
    for row in rows:
        cells = [_escape_cell(v) for v in row]
        # تعداد سلول‌ها را با هدر هم‌تراز می‌کند
        if len(cells) < len(header_list):
            cells += [""] * (len(header_list) - len(cells))
        lines.append("| " + " | ".join(cells[: len(header_list)]) + " |")
    return "\n".join(lines)


def _escape_cell(value: Any) -> str:
    if value is None:
        return "—"
    text = str(value)
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ").strip()


# --- رندر قالب ---------------------------------------------------------------


def render(template: str, context: Mapping[str, Any]) -> str:
    """جایگذاری ${name} — برای کلیدهای ناموجود هشدار نمی‌دهد (safe)."""
    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = context.get(key, match.group(0))
        return str(value)

    return re.sub(r"\$\{(\w+)\}", replace, template)


# --- اطمینان و وضعیت ---------------------------------------------------------


def confidence_label(level: str) -> str:
    return CONFIDENCE_LABELS_FA.get(level, level)


def confidence_badge(level: str) -> str:
    return f"`{level}` — {confidence_label(level)}"


def status_badge(status: str) -> str:
    labels = {
        "draft": "پیش‌نویس",
        "needs_review": "نیازمند بررسی",
        "verified": "تأییدشده",
    }
    return f"`{status}` — {labels.get(status, status)}"


# --- نام‌گذاری فایل -----------------------------------------------------------


def slugify(text: str) -> str:
    """تبدیل نام عملیات به نام فایل انگلیسی: «ثبت فاکتور فروش» → invoice_create.

    اگر متن لاتین باشد همان است؛ فارسی/عربی با حروف انگلیسی جایگزین نمی‌شود
    (فقط جداکننده‌ها یکدست می‌شوند) چون URL/filename فارسی هم پشتیبانی می‌شود.
    """
    normalized = unicodedata.normalize("NFKC", text.strip().lower())
    normalized = re.sub(r"[\s\-]+", "_", normalized)
    normalized = re.sub(r"[^\w\u0600-\u06FF]+", "", normalized, flags=re.UNICODE)
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized or "operation"


# --- بخش‌های کمکی ------------------------------------------------------------


def bullet_list(items: Iterable[Any]) -> str:
    values = [str(i) for i in items]
    return "\n".join(f"- {v}" for v in values) if values else "- (موردی ثبت نشده)"


def numbered_list(items: Iterable[Any]) -> str:
    return "\n".join(f"{i}. {v}" for i, v in enumerate(items, start=1))


def kv_section(pairs: Mapping[str, Any]) -> str:
    return "\n".join(f"- **{k}:** {v}" for k, v in pairs.items())


def default_documentation_version() -> str:
    return DOCUMENTATION_VERSION
