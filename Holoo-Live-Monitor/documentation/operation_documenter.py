"""تولید مستندات هر عملیات — operation-*.md

طبق طرح، برای هر نشست ضبط فایلی ساخته می‌شود شامل:
نام عملیات، زمان شروع/پایان، جدول‌ها، نوع عملیات، شناسه رکوردها،
مقدار قبل/بعد، ترتیب تغییرات، ارتباطات، تحلیل علت، میزان اطمینان،
پرسش‌های باقی‌مانده، نمونه SQL و نتیجه برای توسعه‌دهنده.

قابلیت پوشاندن اطلاعات حساس حسابداری (شماره تماس، مشخصات اشخاص)
با mask=True فعال می‌شود؛ نسخهٔ خام فقط در storage/ می‌ماند.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import (
    DOCUMENTATION_VERSION,
    OUTPUT_OPERATIONS_DIR,
    PROJECT_NAME,
    SOFTWARE_NAME,
    TEMPLATES_DIR,
)
from documentation.markdown_generator import (
    confidence_badge,
    frontmatter,
    md_table,
    render,
    slugify,
    status_badge,
)
from documentation.version_manager import next_operation_path
from monitoring.event_reader import latest_column_changes
from recorder.operation_analyzer import OperationAnalysis

_TEMPLATE_PATH = TEMPLATES_DIR / "operation.md"

# --- پوشاندن اطلاعات حساس ----------------------------------------------------
MASK_COLUMN_HINTS = (
    "phone", "mobile", "tel", "tell", "address", "postal",
    "شماره", "موبایل", "تلفن", "تماس", "آدرس", "پستی",
    "customer_name", "supplier_name", "person", "name",
    "نام", "شخص", "مشتری", "فروشنده", "خریدار",
)
_PHONE_RE = re.compile(r"(?<!\d)(09\d{9}|0\d{9,10})(?!\d)")


def is_sensitive_column(column: str) -> bool:
    lowered = column.lower()
    return any(hint in lowered for hint in MASK_COLUMN_HINTS)


def mask_value(value: Any) -> str:
    """پوشاندن مقدار حساس: حفظ ۲ کاراکتر اول + ***"""
    if value is None:
        return ""
    text = str(value)
    if len(text) <= 2:
        return "***"
    return text[:2] + "***"


def mask_text(text: str) -> str:
    """پوشاندن الگوهای شمارهٔ تلفن داخل متن آزاد."""
    return _PHONE_RE.sub(lambda m: m.group(1)[:2] + "***" + m.group(1)[-2:], text)


def _mask_event_dict(event: dict[str, Any]) -> dict[str, Any]:
    masked = dict(event)
    pk = masked.get("pk_values") or {}
    masked["pk_values"] = {
        k: (mask_value(v) if is_sensitive_column(k) else v) for k, v in pk.items()
    }
    changes = []
    for change in masked.get("changes", []) or []:
        if is_sensitive_column(change.get("column", "")):
            changes.append({
                **change,
                "old": mask_value(change.get("old")) if change.get("old") is not None else None,
                "new": mask_value(change.get("new")) if change.get("new") is not None else None,
            })
        else:
            changes.append(change)
    masked["changes"] = changes
    if masked.get("key_display"):
        masked["key_display"] = mask_text(str(masked["key_display"]))
    return masked


# --- ساخت سند ------------------------------------------------------------------


def _sequence_table(analysis: OperationAnalysis, mask: bool) -> str:
    rows = []
    for step in analysis.sequence:
        rows.append((
            step["step"],
            step["detected_at"],
            step["table"],
            step["operation"],
            mask_text(str(step["key"])) if mask else step["key"],
        ))
    if not rows:
        return "_رویدادی ثبت نشده است._"
    return md_table(["#", "زمان", "جدول", "عملیات", "کلید رکورد"], rows)


def _tables_section(analysis: OperationAnalysis, mask: bool) -> str:
    if not analysis.tables:
        return "_جدول تغییرکرده‌ای شناسایی نشد._"
    rows = []
    for table in analysis.tables:
        rows.append((
            f"`{table.table}`",
            table.operation,
            table.insert_count,
            table.update_count,
            table.delete_count,
            ", ".join(table.columns_touched) or "—",
        ))
    return md_table(
        ["جدول", "نوع غالب", "INSERT", "UPDATE", "DELETE", "ستون‌های تغییرکرده"],
        rows,
    )


def _values_section(analysis: OperationAnalysis, mask: bool) -> str:
    """مقادیر قبل/بعد فقط آخرین تغییر هر فیلد و رکورد."""
    rows = []
    for event, change in latest_column_changes(analysis.related):
        key = event.key_display
        if mask:
            key = mask_text(key)
        old, new, column = change.old, change.new, change.column
        if mask:
            if is_sensitive_column(column):
                old = mask_value(old) if old is not None else None
                new = mask_value(new) if new is not None else None
            else:
                old = mask_text(str(old)) if old is not None else None
                new = mask_text(str(new)) if new is not None else None
        rows.append((event.table, event.operation, key, column, old, new))
    if not rows:
        return "_مقداری ثبت نشده است._"
    return md_table(
        ["جدول", "عملیات", "کلید رکورد", "ستون", "مقدار قبل", "مقدار بعد"],
        rows,
    )


def _suspicious_section(analysis: OperationAnalysis) -> str:
    if not analysis.suspicious:
        return "_رویداد مشکوکی نبود._"
    rows = []
    for event in analysis.suspicious:
        score = analysis.scores.get(event.event_id or "", "")
        rows.append((
            event.detected_at, event.table, event.operation, event.key_display, score
        ))
    return (
        "این رویدادها **به عملیات نسبت داده نشده‌اند** (شواهد کافی نداشتند):\n\n"
        + md_table(["زمان", "جدول", "عملیات", "کلید", "نمره"], rows)
    )


def build_document(
    session: dict[str, Any],
    analysis: OperationAnalysis,
    mask: bool = False,
    sql_sample: str = "",
) -> str:
    """ساخت محتوای فایل مستندات عملیات."""
    fm = frontmatter({
        "project": PROJECT_NAME,
        "software": SOFTWARE_NAME,
        "operation": analysis.kind,
        "operation_name": session.get("operation", analysis.operation_name),
        "session_id": session.get("id", ""),
        "started_at": session.get("started_at", ""),
        "ended_at": session.get("ended_at", ""),
        "database_version": "SQL Server 2008",   # پس از اتصال واقعی از بازرسی پر می‌شود
        "documentation_version": DOCUMENTATION_VERSION,
        "status": "needs_review" if analysis.confidence != "verified" else "verified",
        "confidence": analysis.confidence,
        "masked": mask,
    })

    context = {
        "operation_name": session.get("operation", analysis.operation_name),
        "display_name": session.get("name", ""),
        "started_at": session.get("started_at", "—"),
        "ended_at": session.get("ended_at", "—"),
        "event_count": len(analysis.related) + len(analysis.suspicious),
        "related_count": len(analysis.related),
        "suspicious_count": len(analysis.suspicious),
        "tables_count": len(analysis.tables),
        "tables_section": _tables_section(analysis, mask),
        "values_section": _values_section(analysis, mask),
        "sequence_section": _sequence_table(analysis, mask),
        "suspicious_section": _suspicious_section(analysis),
        "kind": analysis.kind,
        "kind_confidence": confidence_badge(analysis.kind_confidence),
        "confidence": confidence_badge(analysis.confidence),
        "status": status_badge("needs_review"),
        "evidence_section": "\n".join(f"- {e}" for e in analysis.evidence) or "- (شواهدی ثبت نشد)",
        "questions_section": "\n".join(f"{i}. {q}" for i, q in enumerate(analysis.questions, 1))
        or "- پرسشی باقی نمانده است",
        "sql_sample": sql_sample or "_(پس از شناسایی عملیات‌های مرتبط اضافه می‌شود)_",
    }

    if _TEMPLATE_PATH.exists():
        template = _TEMPLATE_PATH.read_text(encoding="utf-8")
        body = render(template, context)
        return body if body.startswith("---") else f"{fm}\n\n{body}"

    return f"{fm}\n\n{_fallback_body(context)}"


def _fallback_body(ctx: dict[str, Any]) -> str:
    return f"""# {ctx['operation_name']}

## ۱. توضیح عملیات

شروع: {ctx['started_at']} — پایان: {ctx['ended_at']}

## ۲. تغییرات دیتابیس

{ctx['tables_section']}

## ۳. ترتیب اجرا

{ctx['sequence_section']}

## ۴. رویدادهای مشکوک

{ctx['suspicious_section']}

## ۵. منطق کسب‌وکار

{ctx['questions_section']}

## ۶. اطمینان

{ctx['confidence']}
"""


def save_document(
    session: dict[str, Any],
    analysis: OperationAnalysis,
    output_dir: Path | None = None,
    mask: bool = False,
    sql_sample: str = "",
) -> Path:
    """ذخیرهٔ مستندات عملیات با نام استاندارد و نسخه‌بندی خودکار."""
    directory = output_dir or OUTPUT_OPERATIONS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    slug = slugify(session.get("operation") or analysis.operation_name)
    path = next_operation_path(directory, slug)
    content = build_document(session, analysis, mask=mask, sql_sample=sql_sample)
    path.write_text(content, encoding="utf-8")
    return path
