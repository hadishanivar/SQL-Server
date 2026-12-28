"""مدیریت Triggerهای کنترل‌شدهٔ ضبط (بدون اجرا روی دیتابیس اصلی).

طبق طرح:
- این Triggerها را فقط بعد از بررسی دیتابیس و تست روی کپی آن نصب می‌کنیم.
- برای هر تغییر: شناسه رویداد، زمان، جدول و کلید رکورد ذخیره می‌شود.
- هیچ اطلاعاتی از هلو بدون اجازه تغییر یا حذف نمی‌شود.

این ماژول فقط SQL می‌سازد؛ اجرا همیشه نیازمند allow_install=True
و تأیید صریح کاربر است و هرگز روی اتصال اصلی اجرا نمی‌شود.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

CAPTURE_SCHEMA = "monitor"
CAPTURE_TABLE = "capture_events"

# جدول مقصد رویدادها — در دیتابیس برنامه ساخته می‌شود، نه دیتابیس هلو
CREATE_CAPTURE_TABLE_SQL = f"""
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = '{CAPTURE_SCHEMA}')
    EXEC('CREATE SCHEMA [{CAPTURE_SCHEMA}]');
IF OBJECT_ID('{CAPTURE_SCHEMA}.{CAPTURE_TABLE}', 'U') IS NULL
BEGIN
    CREATE TABLE [{CAPTURE_SCHEMA}].[{CAPTURE_TABLE}] (
        event_id     BIGINT IDENTITY(1,1) PRIMARY KEY,
        detected_at  DATETIME NOT NULL DEFAULT GETDATE(),
        spid         INT NOT NULL,
        table_name   SYSNAME NOT NULL,
        action       VARCHAR(6) NOT NULL,          -- INSERT | UPDATE | DELETE
        pk_values    NVARCHAR(500) NULL,           -- کلید رکورد: کلید=مقدار
        row_before   XML NULL,
        row_after    XML NULL
    );
END
"""


def _pk_concat(alias: str, primary_key_columns: list[str]) -> str:
    return " + ', ' + ".join(
        f"'{column}=' + CONVERT(NVARCHAR(200), {alias}.[{column}])"
        for column in primary_key_columns
    )


def _pk_correlation(alias_a: str, alias_b: str, primary_key_columns: list[str]) -> str:
    return " AND ".join(
        f"{alias_a}.[{column}] = {alias_b}.[{column}]"
        for column in primary_key_columns
    )


def build_capture_trigger_sql(
    table: str,
    primary_key_columns: Iterable[str],
    columns: Iterable[str] | None = None,
    schema: str = "dbo",
) -> str:
    """ساخت SQL یک Trigger ضبط برای یک جدول (INSERT/UPDATE/DELETE).

    خروجی فقط‌خواندنی است: داده‌های inserted/deleted را در جدول capture
    می‌نویسد و هیچ رکوردی در جدول اصلی تغییر/حذف نمی‌کند.
    ذخیرهٔ XML با FOR XML PATH روی SQL Server 2008 موجود است.
    """
    pk_list = list(primary_key_columns)
    if not pk_list:
        raise ValueError(f"جدول {table} کلید اصلی ندارد؛ Trigger ضبط برای آن ساخته نمی‌شود.")

    cols = list(columns) if columns else []
    select_list = ", ".join(f"[{c}]" for c in cols) if cols else "*"
    trigger_name = f"trg_monitor_{table}"
    target = f"[{CAPTURE_SCHEMA}].[{CAPTURE_TABLE}]"

    # XML سطر قبل (فقط UPDATE/DELETE) و بعد (INSERT/UPDATE) — همبسته به کلید
    xml_after = (
        f"(SELECT {select_list} FROM inserted i2 "
        f"WHERE {_pk_correlation('i2', 'i', pk_list)} FOR XML PATH('row'), ROOT('data'))"
    )
    xml_before = (
        f"(SELECT {select_list} FROM deleted d "
        f"WHERE {_pk_correlation('d', 'i', pk_list)} FOR XML PATH('row'), ROOT('data'))"
    )
    xml_before_delete = f"(SELECT {select_list} FROM deleted d2 FOR XML PATH('row'), ROOT('data'))"

    return f"""
-- {datetime.now().astimezone().isoformat(timespec='seconds')} — Holoo Live SQL Monitor
-- فقط روی کپی تستی نصب شود؛ دیتابیس اصلی هلو را تغییر نمی‌دهد.
CREATE TRIGGER [{schema}].[{trigger_name}]
ON [{schema}].[{table}]
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @action VARCHAR(6) =
        CASE
            WHEN EXISTS (SELECT 1 FROM inserted) AND EXISTS (SELECT 1 FROM deleted) THEN 'UPDATE'
            WHEN EXISTS (SELECT 1 FROM inserted) THEN 'INSERT'
            ELSE 'DELETE'
        END;

    IF @action IN ('INSERT', 'UPDATE')
        INSERT INTO {target} (spid, table_name, action, pk_values, row_before, row_after)
        SELECT
            @@SPID,
            '{table}',
            @action,
            ({_pk_concat('i', pk_list)}),
            CASE WHEN @action = 'UPDATE' THEN {xml_before} END,
            {xml_after}
        FROM inserted i;

    IF @action = 'DELETE'
        INSERT INTO {target} (spid, table_name, action, pk_values, row_before, row_after)
        SELECT
            @@SPID,
            '{table}',
            'DELETE',
            ({_pk_concat('d', pk_list)}),
            {xml_before_delete},
            NULL
        FROM deleted d;
END;
"""


def build_install_script(tables: Iterable[dict[str, Any]]) -> str:
    """اسکریپت کامل نصب: جدول capture + یک Trigger به ازای هر جدول.

    `tables`: لیستی از {name, primary_key: [..], columns: [..], schema?}
    """
    parts = [
        "-- ==========================================",
        "-- Holoo Live SQL Monitor — Capture Setup",
        "-- فقط روی کپی تستی دیتابیس هلو اجرا شود",
        "-- ==========================================",
        CREATE_CAPTURE_TABLE_SQL.strip(),
    ]
    for table in tables:
        parts.append(build_capture_trigger_sql(
            table["name"],
            table.get("primary_key", []),
            table.get("columns"),
            table.get("schema", "dbo"),
        ))
    return "\n".join(parts)


def require_explicit_confirmation(allow_install: bool, target_is_copy: bool) -> None:
    """نگهبان اصلی: بدون تأیید صریح، هیچ SQL تغییری صادر نمی‌شود."""
    if not allow_install:
        raise PermissionError(
            "نصب Trigger نیازمند allow_install=True است؛ "
            "طبق اصل اول پروژه، دیتابیس هلو بدون اجازه تغییر نمی‌یابد."
        )
    if not target_is_copy:
        raise PermissionError(
            "Triggerها فقط روی کپی تستی نصب می‌شوند، نه دیتابیس اصلی."
        )


def install(
    tables: Iterable[dict[str, Any]],
    allow_install: bool = False,
    target_is_copy: bool = False,
) -> str:
    """بازگردانی اسکریپت نصب — اجرا در مراحل بعد و فقط با تأیید صریح."""
    require_explicit_confirmation(allow_install, target_is_copy)
    return build_install_script(tables)
