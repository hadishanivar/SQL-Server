"""گروه‌بندی رویدادها در تراکنش/دنبالهٔ اجرایی.

رویدادهایی که در یک بازهٔ کوتاه و با یک SPID رخ داده‌اند، احتمالاً
بخشی از یک عملیات واحدند (مثلاً ثبت فاکتور: چند INSERT مرتبط).
ترتیب واقعی رویدادها حفظ می‌شود چون «ترتیب تغییرات» بخشی از مستندات است.

تمام توابع خالص و قابل تست با دادهٔ نمونه‌اند.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from monitoring.event_reader import ChangeEvent


def _parse_ts(event: ChangeEvent) -> datetime:
    try:
        return datetime.fromisoformat(event.detected_at)
    except (TypeError, ValueError):
        return datetime.min


@dataclass
class TransactionGroup:
    """یک دنبالهٔ تغییرات هم‌زمان (احتمالاً یک تراکنش/عملیات)."""

    spid: int | None
    start_at: str
    end_at: str
    events: list[ChangeEvent] = field(default_factory=list)

    @property
    def tables(self) -> list[str]:
        seen: list[str] = []
        for event in self.events:
            if event.table not in seen:
                seen.append(event.table)
        return seen

    def to_dict(self) -> dict:
        return {
            "spid": self.spid,
            "start_at": self.start_at,
            "end_at": self.end_at,
            "event_count": len(self.events),
            "tables": self.tables,
        }


def sort_events(events: Iterable[ChangeEvent]) -> list[ChangeEvent]:
    """ترتیب واقعی رویدادها: زمان، سپس شناسه (برای هم‌زمان‌ها پایدار)."""
    return sorted(events, key=lambda e: (_parse_ts(e), e.event_id or ""))


def group_by_transaction(
    events: Iterable[ChangeEvent],
    max_gap_seconds: float = 5.0,
) -> list[TransactionGroup]:
    """گروه‌بندی رویدادهای هم SPID که بین آن‌ها حداکثر max_gap ثانیه فاصله است.

    رویدادهای بدون SPID با نزدیک‌ترین زمان همسایه گروه می‌شوند.
    """
    ordered = sort_events(events)
    groups: list[TransactionGroup] = []
    current: TransactionGroup | None = None
    current_last: datetime | None = None

    for event in ordered:
        ts = _parse_ts(event)
        same_spid = current is not None and event.spid is not None and current.spid == event.spid
        gap_ok = (
            current_last is not None
            and (ts - current_last).total_seconds() <= max_gap_seconds
        )
        if current is None or not (same_spid and gap_ok):
            current = TransactionGroup(
                spid=event.spid,
                start_at=event.detected_at,
                end_at=event.detected_at,
                events=[event],
            )
            groups.append(current)
        else:
            current.events.append(event)
            current.end_at = event.detected_at
        current_last = ts

    return groups


def merged_timeline(events: Iterable[ChangeEvent]) -> list[dict]:
    """دنبالهٔ مرتب تغییرات به‌صورت سطرهای ساده (برای بخش Execution Sequence)."""
    rows: list[dict] = []
    for index, event in enumerate(sort_events(events), start=1):
        rows.append({
            "step": index,
            "detected_at": event.detected_at,
            "table": event.table,
            "operation": event.operation,
            "key": event.key_display,
            "spid": event.spid,
            "source": event.source,
        })
    return rows
