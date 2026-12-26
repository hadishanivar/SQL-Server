"""تحلیل عملیات ضبط‌شده — ورودی اصلی operation_documenter.

از رویدادهای مرتبط/مشکوک، گزارش زیر را می‌سازد (طبق بخش‌های مستندات):
- نوع عملیات احتمالی (INSERT/UPDATE/DELETE به تفکیک جدول)
- ترتیب واقعی تغییرات
- میزان اطمینان (قطعی/استنباط‌شده/بررسی‌نشده)
- پرسش‌های باقی‌مانده برای تأیید

هیچ چیزی را «قطعی» اعلام نمی‌کند مگر اینکه از خروجی واقعی دیتابیس
خوانده شده باشد؛ تحلیل این مرحله همیشه inferred یا pending است.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable

from core.config import (
    CONFIDENCE_INFERRED,
    CONFIDENCE_PENDING,
    CONFIDENCE_VERIFIED,
)
from monitoring.event_reader import (
    TABLE_SCHEMA_OPERATIONS,
    ChangeEvent,
    OP_DELETE,
    OP_INSERT,
    OP_UPDATE,
)
from monitoring.transaction_tracker import merged_timeline, sort_events


@dataclass
class TableOperation:
    table: str
    operation: str                       # غالب: INSERT | UPDATE | DELETE | MIXED
    insert_count: int = 0
    update_count: int = 0
    delete_count: int = 0
    columns_touched: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "table": self.table,
            "operation": self.operation,
            "insert_count": self.insert_count,
            "update_count": self.update_count,
            "delete_count": self.delete_count,
            "columns_touched": self.columns_touched,
        }


@dataclass
class OperationAnalysis:
    operation_name: str
    kind: str                            # مثلاً invoice_create (استنباطی)
    kind_confidence: str                 # همیشه inferred تا تأیید کاربر
    confidence: str                      # سطح اطمینان کلی سند
    tables: list[TableOperation] = field(default_factory=list)
    sequence: list[dict[str, Any]] = field(default_factory=list)
    related: list[ChangeEvent] = field(default_factory=list)
    suspicious: list[ChangeEvent] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    questions: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)

    @property
    def changed_table_names(self) -> list[str]:
        return [t.table for t in self.tables]

    @property
    def suspicious_table_names(self) -> list[str]:
        seen: list[str] = []
        for event in self.suspicious:
            if event.table not in seen:
                seen.append(event.table)
        return seen

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation_name": self.operation_name,
            "kind": self.kind,
            "kind_confidence": self.kind_confidence,
            "confidence": self.confidence,
            "tables": [t.to_dict() for t in self.tables],
            "sequence": self.sequence,
            "related_count": len(self.related),
            "suspicious_count": len(self.suspicious),
            "scores": self.scores,
            "questions": self.questions,
            "evidence": self.evidence,
        }


def _dominant_operation(counts: Counter) -> str:
    if not counts:
        return "UNKNOWN"
    if len(counts) > 1:
        return "MIXED"
    return next(iter(counts))


def _infer_kind(operation_name: str, tables: list[TableOperation]) -> str:
    """نوع عملیات از نام واردشده + الگوی رکوردها (استنباطی)."""
    slug = "".join(
        ch if ch.isalnum() else "_" for ch in operation_name.lower()
    ).strip("_")
    if slug:
        return slug
    inserts = sum(t.insert_count for t in tables)
    if inserts and all(t.delete_count == 0 for t in tables):
        return "record_create"
    return "record_change"


def analyze(
    operation_name: str,
    related: Iterable[ChangeEvent],
    suspicious: Iterable[ChangeEvent] = (),
    scores: dict[str, float] | None = None,
) -> OperationAnalysis:
    """ساخت تحلیل کامل از رویدادهای یک نشست ضبط."""
    related_list = sort_events(related)
    suspicious_list = sort_events(suspicious)

    # --- جدول‌های تغییرکرده به تفکیک نوع عملیات ----------------------------
    per_table: dict[str, TableOperation] = {}
    counters: dict[str, Counter] = defaultdict(Counter)
    touched: dict[str, set[str]] = defaultdict(set)
    for event in related_list:
        op = per_table.setdefault(event.table, TableOperation(table=event.table, operation=""))
        counters[event.table][event.operation] += 1
        if event.operation in TABLE_SCHEMA_OPERATIONS:
            touched[event.table].add(event.operation)
        else:
            touched[event.table].update(event.changed_columns)
        if event.operation == OP_INSERT:
            op.insert_count += 1
        elif event.operation == OP_UPDATE:
            op.update_count += 1
        elif event.operation == OP_DELETE:
            op.delete_count += 1
    for table, op in per_table.items():
        op.operation = _dominant_operation(counters[table])
        op.columns_touched = sorted(touched[table])
    tables = sorted(per_table.values(), key=lambda t: t.table)

    # --- سطح اطمینان --------------------------------------------------------
    spids = {e.spid for e in related_list if e.spid is not None}
    evidence: list[str] = []
    questions: list[str] = []

    if not related_list:
        confidence = CONFIDENCE_PENDING
        evidence.append("هیچ رویداد مرتبطی در بازهٔ ضبط شناسایی نشد.")
        questions.append("آیا عملیات واقعاً در بازهٔ ضبط انجام شد؟")
        questions.append("آیا موتور تشخیص تغییر فعال بوده است؟")
    else:
        confidence = CONFIDENCE_INFERRED
        evidence.append(f"{len(related_list)} رویداد مرتبط در {len(tables)} جدول شناسایی شد.")
        if len(spids) == 1:
            evidence.append(f"همهٔ رویدادها با یک SPID مشترک ({next(iter(spids))}) بوده‌اند.")
        else:
            questions.append("رویدادها چند SPID دارند؛ آیا همه متعلق به همین عملیات‌اند؟")
        if suspicious_list:
            questions.append(
                "رویدادهای مشکوک: "
                + ", ".join(sorted({e.table for e in suspicious_list}))
                + " — آیا مرتبط‌اند؟"
            )

    for table in tables:
        if table.operation == "MIXED":
            questions.append(
                f"جدول {table.table} هم INSERT و هم UPDATE/DELETE دارد؛ الگو را بررسی کنید."
            )
    if not tables and suspicious_list:
        questions.append("همهٔ رویدادها مشکوک بودند؛ بازهٔ ضبط یا جدول‌های هسته را بررسی کنید.")

    questions.append("آیا جدول‌های فهرست‌شده جدول‌های اصلی این عملیات‌اند؟ (تأیید نهایی)")

    kind = _infer_kind(operation_name, tables)
    return OperationAnalysis(
        operation_name=operation_name,
        kind=kind,
        kind_confidence=CONFIDENCE_INFERRED,   # نوع عملیات هرگز بدون تأیید قطعی نمی‌شود
        confidence=confidence,
        tables=tables,
        sequence=merged_timeline(related_list),
        related=related_list,
        suspicious=suspicious_list,
        scores=dict(scores or {}),
        questions=questions,
        evidence=evidence,
    )
