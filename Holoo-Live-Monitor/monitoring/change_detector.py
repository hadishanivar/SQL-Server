"""استراتژی‌های تشخیص تغییر (مرحلهٔ ۴ طرح: انتخاب موتور تشخیص تغییر).

سه گزینهٔ واقعی برای SQL Server 2008:
1. CDC  — اگر Edition و وضعیت نصب اجازه دهد (sql2008_compatibility).
2. Triggerهای کنترل‌شده — فقط روی کپی دیتابیس و پس از تست (audit_manager).
3. Polling بر اساس ستون rowversion/timestamp — بدون دست زدن به دیتابیس.

طبق طرح: این Triggerها را فقط بعد از بررسی دیتابیس و تست روی کپی آن
نصب می‌کنیم؛ برای هر تغییر شناسه رویداد، زمان، جدول و کلید رکورد ذخیره می‌شود.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Iterable

from database.sql2008_compatibility import recommended_strategy
from monitoring.event_reader import ChangeEvent, OP_DELETE, OP_INSERT, OP_UPDATE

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
    """مقایسهٔ دوره‌ای ردیف‌ها بر اساس ستون rowversion/timestamp.

    بدون هیچ تغییری در دیتابیس هلو کار می‌کند؛ هزینهٔ آن poll دوره‌ای است.
    """

    name = STRATEGY_POLL

    def __init__(self, rowversion_tables: Iterable[str] | None = None) -> None:
        self.rowversion_tables = set(rowversion_tables or [])

    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        # پس از شناسایی ستون‌های rowversion در schema_reader پیاده‌سازی می‌شود:
        # SELECT pk, rowversion FROM <table> WHERE rowversion > @last
        raise NotImplementedError("Polling پس از شناسایی ستون‌های rowversion پیاده‌سازی می‌شود.")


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


def choose_strategy(edition: str, product_version: str, schema: Any = None) -> ChangeDetectionStrategy:
    """انتخاب خودکار استراتژی: CDC در صورت پشتیبانی، وگرنه Trigger یا Polling.

    طبق طرح: اگر CDC از نظر نسخه/تنظیمات قابل استفاده نباشد،
    سراغ Triggerهای کنترل‌شده می‌رویم (پس از تست روی کپی).
    """
    preferred = recommended_strategy(edition, product_version)
    if preferred == STRATEGY_CDC:
        return CdcStrategy()
    # مسیر امن‌تر برای شروع: Polling بدون دست زدن به دیتابیس؛
    # Trigger فقط پس از تست روی کپی فعال می‌شود.
    if schema is not None:
        return PollingStrategy(detect_rowversion_tables(schema))
    return TriggerStrategy()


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
]
