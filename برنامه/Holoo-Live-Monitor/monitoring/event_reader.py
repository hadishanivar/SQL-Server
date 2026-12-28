"""مدل رویداد تغییر و خواندن/نگاشتن آن (رویدادهای ضبط‌شدهٔ خام).

ChangeEvent زبان مشترک بین موتور تشخیص تغییر، ضبط‌کنندهٔ عملیات
و مستندساز است. برای ذخیره در SQLite به dict/JSON تبدیل می‌شود.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Iterable

# --- عملیات روی رکورد -------------------------------------------------------
OP_INSERT = "INSERT"
OP_UPDATE = "UPDATE"
OP_DELETE = "DELETE"

# Schema changes use the same event envelope so they can flow through the
# existing event bus without being confused with row-level events.
OP_CREATE_TABLE = "CREATE_TABLE"
OP_DROP_TABLE = "DROP_TABLE"
OP_ADD_COLUMN = "ADD_COLUMN"
OP_DROP_COLUMN = "DROP_COLUMN"
OP_ALTER_COLUMN = "ALTER_COLUMN"

ROW_OPERATIONS = frozenset({OP_INSERT, OP_UPDATE, OP_DELETE})
SCHEMA_OPERATIONS = frozenset({
    OP_CREATE_TABLE,
    OP_DROP_TABLE,
    OP_ADD_COLUMN,
    OP_DROP_COLUMN,
    OP_ALTER_COLUMN,
})
TABLE_SCHEMA_OPERATIONS = frozenset({OP_CREATE_TABLE, OP_DROP_TABLE})


def is_schema_operation(operation: str) -> bool:
    return operation in SCHEMA_OPERATIONS


# --- منبع تشخیص (استراتژی) --------------------------------------------------
SOURCE_CDC = "cdc"
SOURCE_TRIGGER = "trigger"
SOURCE_POLL = "poll"
SOURCE_UNKNOWN = "unknown"


@dataclass
class ColumnChange:
    """تغییر یک ستون: مقدار قبل و بعد (برای INSERT فقط new، برای DELETE فقط old)."""

    column: str
    old: Any = None
    new: Any = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ColumnChange:
        return cls(column=data["column"], old=data.get("old"), new=data.get("new"))


@dataclass
class ChangeEvent:
    """یک تغییر شناسایی‌شده روی ردیف یا شیء schema دیتابیس."""

    table: str
    operation: str                     # row operation or schema operation
    detected_at: str = ""              # ISO timestamp
    spid: int | None = None            # شناسهٔ نشست SQL Server
    schema: str = "dbo"
    pk_values: dict[str, Any] = field(default_factory=dict)
    changes: list[ColumnChange] = field(default_factory=list)
    source: str = SOURCE_UNKNOWN       # cdc | trigger | poll | unknown
    transaction_id: str | None = None
    event_id: str | None = None        # شناسهٔ یکتا برای ترتیب

    def __post_init__(self) -> None:
        if self.operation not in ROW_OPERATIONS | SCHEMA_OPERATIONS:
            raise ValueError(f"نوع عملیات نامعتبر: {self.operation}")
        if not self.detected_at:
            self.detected_at = datetime.now().astimezone().isoformat(timespec="milliseconds")
        if not self.event_id:
            self.event_id = f"{self.detected_at}-{self.table}-{id(self)}"

    @property
    def changed_columns(self) -> list[str]:
        return [c.column for c in self.changes]

    @property
    def key_display(self) -> str:
        if not self.pk_values:
            return "—"
        return ", ".join(f"{k}={v}" for k, v in self.pk_values.items())

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["changes"] = [c.to_dict() for c in self.changes]
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, default=str)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChangeEvent:
        payload = dict(data)
        payload["changes"] = [ColumnChange.from_dict(c) for c in payload.get("changes", [])]
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in payload.items() if k in known})

    @classmethod
    def from_json(cls, raw: str) -> ChangeEvent:
        return cls.from_dict(json.loads(raw))


def changes_from_before_after(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> list[ColumnChange]:
    """ساخت فهرست تغییرات از دو snapshot قبل/بعد (برای UPDATE)."""
    if before is None and after is None:
        return []
    keys = set(before or {}) | set(after or {})
    result: list[ColumnChange] = []
    for key in sorted(keys):
        old = (before or {}).get(key)
        new = (after or {}).get(key)
        if old != new:
            result.append(ColumnChange(column=key, old=old, new=new))
    return result


def latest_column_changes(
    events: Iterable[ChangeEvent],
) -> list[tuple[ChangeEvent, ColumnChange]]:
    """فقط آخرین تغییر هر فیلد در هر رکورد را برگرداند.

    این تابع روی رویدادهای ورودی تغییری ایجاد نمی‌کند و نشست‌های SQLite یا
    دیتابیس SQL Server را پاک نمی‌کند؛ فقط برای نمایش زنده/گزارش استفاده می‌شود.
    identity شامل جدول، کلید رکورد و نام ستون است تا تغییرات رکوردهای مختلف
    با هم تداخل پیدا نکنند. رویدادهای schema جدا نگه داشته می‌شوند تا هر
    ایجاد/حذف شیء در گزارش باقی بماند.
    """
    latest: dict[tuple[Any, ...], tuple[int, ChangeEvent, ColumnChange]] = {}
    schema_changes: list[tuple[int, ChangeEvent, ColumnChange]] = []
    for index, event in enumerate(events):
        key_token = json.dumps(
            event.pk_values, sort_keys=True, ensure_ascii=False, default=str
        )
        for change in event.changes:
            if is_schema_operation(event.operation):
                # Schema objects do not have row primary keys.  Keep each
                # schema event so CREATE -> DROP or ADD_COLUMN -> DROP_COLUMN
                # cannot erase one another from the live/audit display.
                schema_changes.append((index, event, change))
                continue
            identity = (event.schema, event.table, key_token, change.column)
            latest[identity] = (index, event, change)
    ordered = sorted(
        [*latest.values(), *schema_changes], key=lambda item: item[0]
    )
    return [(event, change) for _, event, change in ordered]
