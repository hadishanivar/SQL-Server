"""استراتژی‌های تشخیص تغییر برای SQL Server.

Polling با snapshot و baseline پیاده‌سازی شده و فقط SELECT اجرا می‌کند.
CDC و Triggerهای کنترل‌شده گزینه‌های اختیاری هستند و بدون پیاده‌سازی/تنظیمات
اختصاصی سرور فعال نمی‌شوند. نصب Trigger هرگز به‌صورت خودکار انجام نمی‌شود.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Iterable

from monitoring.event_reader import (
    OP_ADD_COLUMN,
    OP_ALTER_COLUMN,
    OP_CREATE_TABLE,
    OP_DELETE,
    OP_DROP_COLUMN,
    OP_DROP_TABLE,
    OP_INSERT,
    OP_UPDATE,
    ChangeEvent,
)
from monitoring.full_polling import FullDatabasePoller
from monitoring.polling import SnapshotPoller

STRATEGY_CDC = "cdc"
STRATEGY_TRIGGER = "trigger"
STRATEGY_POLL = "polling"


class ChangeDetectionStrategy(ABC):
    """رابط مشترک همهٔ موتورهای تشخیص تغییر."""

    name: str = "base"

    @abstractmethod
    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        """بازگردانی تغییرات جدید از آخرین بررسی."""

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "active": True}


class CdcStrategy(ChangeDetectionStrategy):
    """خواندن از جدول‌های capture دیتابیس هلو (نیازمند فعال‌سازی CDC)."""

    name = STRATEGY_CDC

    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        # پس از تأیید فعال بودن CDC روی سرور واقعی پیاده‌سازی می‌شود:
        # SELECT * FROM cdc.fn_cdc_get_all_changes_<capture_instance>(...)
        raise NotImplementedError("خواندن CDC پس از تأیید وضعیت سرور پیاده‌سازی می‌شود.")


class TriggerStrategy(ChangeDetectionStrategy):
    """خواندن از جدول‌های ضبط ساخته‌شده توسط audit_manager."""

    name = STRATEGY_TRIGGER

    def __init__(self, capture_schema: str = "monitor") -> None:
        self.capture_schema = capture_schema

    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        # پس از نصب Triggerها روی کپی تستی و تأیید خروجی:
        # SELECT ... FROM monitor.capture_events WHERE detected_at > @since
        raise NotImplementedError("خواندن رویدادهای Trigger پس از نصب روی کپی تستی پیاده‌سازی می‌شود.")


class PollingStrategy(ChangeDetectionStrategy):
    """Polling فقط‌خواندنی با baseline و مقایسهٔ snapshot قبل/بعد.

    برخلاف CDC/Trigger، برای فعال‌سازی نیازی به تغییر دیتابیس نیست. حالت
    ``full_database`` کل schema و ردیف‌های دیتابیس انتخاب‌شده را بررسی می‌کند.
    """

    name = STRATEGY_POLL

    def __init__(
        self,
        rowversion_tables: Iterable[str] | None = None,
        *,
        full_database: bool = False,
        **kwargs: Any,
    ) -> None:
        if full_database:
            # Full mode discovers the schema afresh on every poll.  The
            # inspector's schema is a starting hint, not a stale target list.
            kwargs.pop("schema", None)
            self._poller = FullDatabasePoller(**kwargs)
            self.rowversion_tables = set()
        else:
            self._poller = SnapshotPoller(
                rowversion_tables=rowversion_tables, **kwargs
            )
            self.rowversion_tables = self._poller.rowversion_tables

    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        return self._poller.poll(since)

    def reset(self) -> None:
        self._poller.reset()

    @property
    def warnings(self) -> list[str]:
        return list(self._poller.warnings)


def detect_rowversion_tables(schema: Any) -> list[str]:
    """نام جدول‌هایی که ستون rowversion/timestamp دارند (ورودی: DatabaseSchema).

    فعلاً بر اساس ستون‌های موجود در مدل؛ در مرحلهٔ اتصال واقعی،
    پرس‌وجوی sys.columns (sys.types.name IN ('timestamp','rowversion')) اضافه می‌شود.
    """
    result: list[str] = []
    for table in getattr(schema, "tables", []):
        for column in table.columns:
            if column.data_type in ("timestamp", "rowversion"):
                result.append(table.name)
                break
    return result


def choose_strategy(
    edition: str,
    product_version: str,
    schema: Any = None,
    *,
    strategy: str = STRATEGY_POLL,
    **kwargs: Any,
) -> ChangeDetectionStrategy:
    """انتخاب استراتژی با پیش‌فرض امن و فقط‌خواندنی Polling.

    CDC و Trigger فقط با درخواست صریح انتخاب می‌شوند و همچنان نیازمند
    پیاده‌سازی/تنظیمات اختصاصی سرور هستند. Polling برای شروع نیازی به
    تغییر دیتابیس ندارد.
    """
    del edition, product_version  # retained for API compatibility
    if strategy == STRATEGY_CDC:
        return CdcStrategy()
    if strategy == STRATEGY_TRIGGER:
        return TriggerStrategy()
    if strategy != STRATEGY_POLL:
        raise ValueError(f"Unknown change detection strategy: {strategy}")
    return PollingStrategy(schema=schema, **kwargs)


__all__ = [
    "ChangeDetectionStrategy",
    "CdcStrategy",
    "TriggerStrategy",
    "PollingStrategy",
    "choose_strategy",
    "detect_rowversion_tables",
    "STRATEGY_CDC",
    "STRATEGY_TRIGGER",
    "STRATEGY_POLL",
    # re-export برای راحتی مصرف‌کننده‌ها
    "ChangeEvent",
    "OP_INSERT",
    "OP_UPDATE",
    "OP_DELETE",
    "OP_CREATE_TABLE",
    "OP_DROP_TABLE",
    "OP_ADD_COLUMN",
    "OP_DROP_COLUMN",
    "OP_ALTER_COLUMN",
]
