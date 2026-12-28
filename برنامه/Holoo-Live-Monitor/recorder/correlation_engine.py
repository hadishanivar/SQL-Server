"""موتور همبستگی — جدا کردن رویدادهای مرتبط از «رویدادهای مشکوک».

طبق طرح: برنامه تغییرات نامرتبط را هم به‌عنوان رویدادهای مشکوک نشان
می‌دهد و بدون شواهد کافی آن‌ها را به عملیات فاکتور نسبت نمی‌دهد.

شاخص‌ها (وزن‌دهی شفاف و قابل تست):
- بازهٔ زمانی ضبط (داخل بازه = شواهد زمانی)
- فاصلهٔ ارتباطی با جدول‌های هستهٔ عملیات (نقشهٔ FK)
- هم‌SPID بودن با بیشتر رویدادهای مرتبط

هر رویداد «score» بین 0 تا 1 می‌گیرد؛ زیر آستانه = مشکوک.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable

from database.relationship_reader import RelationshipMap
from monitoring.event_reader import ChangeEvent

# وزن‌های شاخص — جمع = 1.0
WEIGHT_TIME = 0.40
WEIGHT_RELATION = 0.40
WEIGHT_SPID = 0.20

DEFAULT_THRESHOLD = 0.5


@dataclass
class CorrelationContext:
    """بافت یک نشست ضبط: بازه، جدول‌های هسته و نقشهٔ ارتباطات."""

    started_at: str
    ended_at: str = ""
    core_tables: set[str] = field(default_factory=set)     # جدول‌های هدف عملیات
    dominant_spid: int | None = None
    relationship: RelationshipMap | None = None
    max_distance: int = 2                                  # حداکثر پرش FK برای «مرتبط»

    @classmethod
    def from_times(
        cls,
        started_at: str,
        ended_at: str | None = None,
        core_tables: Iterable[str] | None = None,
    ) -> CorrelationContext:
        return cls(
            started_at=started_at,
            ended_at=ended_at or datetime.now().astimezone().isoformat(),
            core_tables=set(core_tables or ()),
        )

    @classmethod
    def from_events(
        cls,
        started_at: str,
        ended_at: str | None = None,
        events: Iterable[ChangeEvent] | None = None,
        core_tables: Iterable[str] | None = None,
        relationship: RelationshipMap | None = None,
    ) -> CorrelationContext:
        """بافت با استخراج خودکار جدول هسته و SPID غالب از رویدادها."""
        event_list = list(events or [])
        cores = set(core_tables) if core_tables else infer_core_tables(event_list)
        return cls(
            started_at=started_at,
            ended_at=ended_at or datetime.now().astimezone().isoformat(),
            core_tables=cores,
            dominant_spid=dominant_spid(event_list),
            relationship=relationship,
        )


def _parse(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None


def time_score(event: ChangeEvent, context: CorrelationContext) -> float:
    """1.0 اگر در بازهٔ ضبط باشد؛ خطی کم می‌شود تا خارج از بازه → 0."""
    ts = _parse(event.detected_at)
    start, end = _parse(context.started_at), _parse(context.ended_at)
    if ts is None or start is None:
        return 0.0
    if end is not None and ts > end:
        # خارج از بازهٔ پایان: هرچه دورتر، نمرهٔ کمتر
        overshoot = (ts - end).total_seconds()
        return max(0.0, 1.0 - overshoot / 60.0)
    if ts < start:
        overshoot = (start - ts).total_seconds()
        return max(0.0, 1.0 - overshoot / 60.0)
    return 1.0


def relation_score(event: ChangeEvent, context: CorrelationContext) -> float:
    """نزدیکی جدول رویداد به جدول‌های هسته از طریق نقشهٔ FK."""
    if not context.core_tables:
        # بدون جدول هسته، شواهد رابطه‌ای نداریم → خنثی (0.5)
        return 0.5
    if event.table in context.core_tables:
        return 1.0
    if context.relationship is None:
        return 0.0
    distances = [
        context.relationship.distance(event.table, core)
        for core in context.core_tables
    ]
    valid = [d for d in distances if d is not None and d > 0]
    if not valid:
        return 0.0
    best = min(valid)
    if best <= context.max_distance:
        # فاصلهٔ 1 → 0.8 ، فاصلهٔ 2 → 0.6 ، ...
        return max(0.0, 1.0 - 0.2 * best)
    return 0.0


def spid_score(event: ChangeEvent, context: CorrelationContext) -> float:
    if context.dominant_spid is None or event.spid is None:
        return 0.5   # شواهدی نداریم → خنثی
    return 1.0 if event.spid == context.dominant_spid else 0.0


def score_event(event: ChangeEvent, context: CorrelationContext) -> float:
    score = (
        WEIGHT_TIME * time_score(event, context)
        + WEIGHT_RELATION * relation_score(event, context)
        + WEIGHT_SPID * spid_score(event, context)
    )
    return round(min(1.0, max(0.0, score)), 3)


def dominant_spid(events: Iterable[ChangeEvent]) -> int | None:
    """SPID پرتکرارترین رویدادها (شواهد نشست مشترک)."""
    counts: dict[int, int] = {}
    for event in events:
        if event.spid is not None:
            counts[event.spid] = counts.get(event.spid, 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda kv: kv[1])[0]


def infer_core_tables(events: Iterable[ChangeEvent], max_tables: int = 3) -> set[str]:
    """جدول‌های پرتکرارترین عملیات INSERT/UPDATE به‌عنوان هستهٔ عملیات.

    حدس اولیه است و در مستندات با سطح «استنباط‌شده» ثبت می‌شود.
    """
    counts: dict[str, int] = {}
    for event in events:
        counts[event.table] = counts.get(event.table, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {name for name, _ in ranked[:max_tables]}


def partition_events(
    events: Iterable[ChangeEvent],
    context: CorrelationContext,
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[list[ChangeEvent], list[ChangeEvent], dict[str, float]]:
    """تقسیم رویدادها به (مرتبط، مشکوک) + نمرهٔ هر رویداد.

    هیچ رویدادی بدون شواهد کافی (نمره < threshold) به عملیات نسبت داده نمی‌شود.
    """
    related: list[ChangeEvent] = []
    suspicious: list[ChangeEvent] = []
    scores: dict[str, float] = {}
    for event in events:
        score = score_event(event, context)
        scores[event.event_id or f"{event.table}-{event.detected_at}"] = score
        if score >= threshold:
            related.append(event)
        else:
            suspicious.append(event)
    return related, suspicious, scores
