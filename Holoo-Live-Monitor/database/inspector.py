"""بازرسی فقط‌خواندنی ساختار دیتابیس (نسخهٔ SQL Server 2008).

پرس‌وجوها عیناً با اسکریپت scripts/holoo_inspector.sql (بخش‌های ۱ تا ۱۲)
یکسان‌اند تا خروجی SSMS و خروجی برنامه قابل مقایسه باشند.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from core.config import ConnectionConfig
from database.connection import connect

# --- پرس‌وجوهای فقط‌خواندنی (بخش‌های اسکریپت بازرسی) ------------------------

QUERY_SERVER_INFO = """
SELECT
    @@SERVERNAME AS ServerName,
    @@VERSION AS SQLVersion,
    SERVERPROPERTY('Edition') AS Edition,
    SERVERPROPERTY('ProductVersion') AS ProductVersion,
    DB_NAME() AS CurrentDatabase
"""

QUERY_DATABASE_INFO = """
SELECT name, state_desc, recovery_model_desc, compatibility_level
FROM sys.databases
WHERE name = DB_NAME()
"""

QUERY_TABLES = """
SELECT s.name AS SchemaName, t.name AS TableName, t.create_date, t.modify_date
FROM sys.tables t
INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
ORDER BY t.name
"""

QUERY_COLUMNS = """
SELECT t.name AS TableName, c.name AS ColumnName, ty.name AS DataType,
       c.max_length, c.precision, c.scale, c.is_nullable, c.is_identity
FROM sys.tables t
INNER JOIN sys.columns c ON t.object_id = c.object_id
INNER JOIN sys.types ty ON c.user_type_id = ty.user_type_id
ORDER BY t.name, c.column_id
"""

QUERY_PRIMARY_KEYS = """
SELECT t.name AS TableName, c.name AS PrimaryKeyColumn, i.name AS IndexName
FROM sys.tables t
INNER JOIN sys.indexes i ON t.object_id = i.object_id
INNER JOIN sys.index_columns ic ON i.object_id = ic.object_id AND i.index_id = ic.index_id
INNER JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
WHERE i.is_primary_key = 1
ORDER BY t.name, ic.key_ordinal
"""

QUERY_FOREIGN_KEYS = """
SELECT fk.name AS ForeignKeyName,
       OBJECT_NAME(fk.parent_object_id) AS SourceTable,
       COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS SourceColumn,
       OBJECT_NAME(fk.referenced_object_id) AS TargetTable,
       COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS TargetColumn
FROM sys.foreign_keys fk
INNER JOIN sys.foreign_key_columns fkc ON fk.object_id = fkc.constraint_object_id
"""

QUERY_TRIGGERS = """
SELECT name, OBJECT_NAME(parent_id) AS TableName, is_disabled
FROM sys.triggers
"""

QUERY_PROCEDURES = """
SELECT name, create_date, modify_date
FROM sys.procedures
ORDER BY name
"""

QUERY_VIEWS = """
SELECT s.name AS SchemaName, v.name AS ViewName, v.create_date, v.modify_date
FROM sys.views v
INNER JOIN sys.schemas s ON v.schema_id = s.schema_id
ORDER BY v.name
"""

QUERY_INDEXES = """
SELECT t.name AS TableName, i.name AS IndexName, i.type_desc AS IndexType,
       i.is_unique, i.is_primary_key, i.is_unique_constraint
FROM sys.indexes i
INNER JOIN sys.tables t ON i.object_id = t.object_id
WHERE i.index_id > 0
ORDER BY t.name, i.name
"""

QUERY_CONSTRAINTS = """
SELECT t.name AS TableName, c.name AS ConstraintName, c.type_desc AS ConstraintType
FROM sys.check_constraints c
INNER JOIN sys.tables t ON c.parent_object_id = t.object_id
UNION ALL
SELECT t.name, c.name, c.type_desc
FROM sys.key_constraints c
INNER JOIN sys.tables t ON c.parent_object_id = t.object_id
ORDER BY 1, 3, 2
"""

QUERY_DEFAULTS = """
SELECT OBJECT_NAME(parent_object_id) AS TableName, name AS DefaultConstraintName, definition
FROM sys.default_constraints
ORDER BY 1, 2
"""

QUERY_ROW_COUNTS = """
SELECT s.name AS SchemaName, t.name AS TableName, SUM(p.rows) AS ApproxRowCount
FROM sys.tables t
INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
LEFT JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY s.name, t.name
ORDER BY s.name, t.name
"""

ALL_QUERIES: dict[str, str] = {
    "server_info": QUERY_SERVER_INFO,
    "database_info": QUERY_DATABASE_INFO,
    "tables": QUERY_TABLES,
    "columns": QUERY_COLUMNS,
    "primary_keys": QUERY_PRIMARY_KEYS,
    "foreign_keys": QUERY_FOREIGN_KEYS,
    "triggers": QUERY_TRIGGERS,
    "procedures": QUERY_PROCEDURES,
    "views": QUERY_VIEWS,
    "indexes": QUERY_INDEXES,
    "constraints": QUERY_CONSTRAINTS,
    "defaults": QUERY_DEFAULTS,
    "row_counts": QUERY_ROW_COUNTS,
}


def _fetch_dicts(cursor: Any) -> list[dict[str, Any]]:
    columns = [d[0] for d in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


class Inspector:
    """اجرای پرس‌وجوهای بازرسی روی یک اتصال باز و تبدیل به dict."""

    def __init__(self, config: ConnectionConfig, database: str | None = None) -> None:
        self.config = config
        self.database = database
        # Keep the context manager alive for the whole Inspector lifetime.
        # Calling __enter__() on a temporary context manager would finalize
        # its generator immediately and close the connection before query().
        self._connection_context = connect(config, database)
        self._conn = self._connection_context.__enter__()

    def query(self, name: str) -> list[dict[str, Any]]:
        if name not in ALL_QUERIES:
            raise KeyError(f"پرس‌وجوی ناشناخته: {name}")
        cursor = self._conn.cursor()
        cursor.execute(ALL_QUERIES[name])
        return _fetch_dicts(cursor)

    # --- بخش‌های جداگانه (برای تست و استفادهٔ تدریجی) ----------------------
    def server_info(self) -> list[dict[str, Any]]:
        return self.query("server_info")

    def database_info(self) -> list[dict[str, Any]]:
        return self.query("database_info")

    def tables(self) -> list[dict[str, Any]]:
        return self.query("tables")

    def columns(self) -> list[dict[str, Any]]:
        return self.query("columns")

    def primary_keys(self) -> list[dict[str, Any]]:
        return self.query("primary_keys")

    def foreign_keys(self) -> list[dict[str, Any]]:
        return self.query("foreign_keys")

    def triggers(self) -> list[dict[str, Any]]:
        return self.query("triggers")

    def procedures(self) -> list[dict[str, Any]]:
        return self.query("procedures")

    def views(self) -> list[dict[str, Any]]:
        return self.query("views")

    def indexes(self) -> list[dict[str, Any]]:
        return self.query("indexes")

    def constraints(self) -> list[dict[str, Any]]:
        return self.query("constraints")

    def defaults(self) -> list[dict[str, Any]]:
        return self.query("defaults")

    def row_counts(self) -> list[dict[str, Any]]:
        return self.query("row_counts")

    def full_report(self) -> dict[str, Any]:
        """گزارش کامل ساختار — ورودی اصلی database_documenter."""
        report: dict[str, Any] = {
            "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "read_only": True,
        }
        for name in ALL_QUERIES:
            report[name] = self.query(name)
        return report

    def close(self) -> None:
        context = self._connection_context
        self._conn = None
        self._connection_context = None
        if context is not None:
            context.__exit__(None, None, None)
