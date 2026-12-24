"""Read-only catalog inspection queries for SQL Server 2008+.

Every statement in ``READ_ONLY_QUERIES`` is a plain SELECT against
catalog views (sys.*) — no CDC, no triggers, no DDL, no writes of any
kind. ``run_query`` enforces this at runtime as a second line of
defense.

Result blocks are ``{"headers": [...], "rows": [tuple, ...]}``, where
headers come from ``cursor.description`` so they can never drift from
the actual SELECT list.
"""
from __future__ import annotations

from typing import Any

# (section key, SQL) — order defines the order of the generated document.
READ_ONLY_QUERIES: list[tuple[str, str]] = [
    (
        "server",
        """
        SELECT @@SERVERNAME AS ServerName,
               @@VERSION AS SQLVersion,
               CAST(SERVERPROPERTY('Edition') AS nvarchar(128)) AS Edition,
               CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(30)) AS ProductVersion,
               CAST(SERVERPROPERTY('ProductLevel') AS nvarchar(30)) AS ProductLevel,
               DB_NAME() AS CurrentDatabase
        """,
    ),
    (
        "database",
        """
        SELECT database_id AS DatabaseId,
               name AS DatabaseName,
               state_desc AS State,
               recovery_model_desc AS RecoveryModel,
               compatibility_level AS CompatibilityLevel,
               collation_name AS Collation
        FROM sys.databases
        WHERE name = DB_NAME()
        """,
    ),
    (
        "tables",
        """
        SELECT s.name AS SchemaName,
               t.name AS TableName,
               ISNULL(SUM(p.rows), 0) AS RowCountApprox,
               t.create_date AS CreatedOn,
               t.modify_date AS ModifiedOn
        FROM sys.tables t
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        LEFT JOIN sys.partitions p
            ON p.object_id = t.object_id AND p.index_id IN (0, 1)
        WHERE t.is_ms_shipped = 0
        GROUP BY s.name, t.name, t.create_date, t.modify_date
        ORDER BY s.name, t.name
        """,
    ),
    (
        "columns",
        """
        SELECT s.name AS SchemaName,
               t.name AS TableName,
               c.column_id AS ColumnId,
               c.name AS ColumnName,
               ty.name AS DataType,
               c.max_length AS MaxLength,
               c.precision AS Precision,
               c.scale AS Scale,
               c.is_nullable AS IsNullable,
               c.is_identity AS IsIdentity,
               c.is_computed AS IsComputed,
               CASE WHEN pk.column_id IS NULL
                    THEN CAST(0 AS bit) ELSE CAST(1 AS bit) END AS IsPrimaryKey
        FROM sys.tables t
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        INNER JOIN sys.columns c ON t.object_id = c.object_id
        INNER JOIN sys.types ty ON c.user_type_id = ty.user_type_id
        LEFT JOIN (
            SELECT ic.object_id, ic.column_id
            FROM sys.indexes i
            INNER JOIN sys.index_columns ic
                ON i.object_id = ic.object_id AND i.index_id = ic.index_id
            WHERE i.is_primary_key = 1
        ) pk ON c.object_id = pk.object_id AND c.column_id = pk.column_id
        WHERE t.is_ms_shipped = 0
        ORDER BY s.name, t.name, c.column_id
        """,
    ),
    (
        "primary_keys",
        """
        SELECT s.name AS SchemaName,
               t.name AS TableName,
               ic.key_ordinal AS KeyOrdinal,
               c.name AS ColumnName,
               i.name AS IndexName
        FROM sys.tables t
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        INNER JOIN sys.indexes i
            ON t.object_id = i.object_id AND i.is_primary_key = 1
        INNER JOIN sys.index_columns ic
            ON i.object_id = ic.object_id AND i.index_id = ic.index_id
        INNER JOIN sys.columns c
            ON ic.object_id = c.object_id AND ic.column_id = c.column_id
        ORDER BY s.name, t.name, ic.key_ordinal
        """,
    ),
    (
        "foreign_keys",
        """
        SELECT fk.name AS ForeignKeyName,
               OBJECT_SCHEMA_NAME(fk.parent_object_id) AS SourceSchema,
               OBJECT_NAME(fk.parent_object_id) AS SourceTable,
               COL_NAME(fkc.parent_object_id, fkc.parent_column_id) AS SourceColumn,
               OBJECT_SCHEMA_NAME(fk.referenced_object_id) AS TargetSchema,
               OBJECT_NAME(fk.referenced_object_id) AS TargetTable,
               COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS TargetColumn,
               fkc.constraint_column_id AS ColumnOrdinal,
               fk.delete_referential_action AS OnDelete,
               fk.update_referential_action AS OnUpdate
        FROM sys.foreign_keys fk
        INNER JOIN sys.foreign_key_columns fkc
            ON fk.object_id = fkc.constraint_object_id
        ORDER BY fk.name, fkc.constraint_column_id
        """,
    ),
    (
        "indexes",
        """
        SELECT s.name AS SchemaName,
               t.name AS TableName,
               i.name AS IndexName,
               i.type_desc AS IndexType,
               i.is_unique AS IsUnique,
               ic.key_ordinal AS KeyOrdinal,
               ic.is_included_column AS IsIncluded,
               ic.is_descending AS IsDescending,
               c.name AS ColumnName
        FROM sys.tables t
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        INNER JOIN sys.indexes i ON t.object_id = i.object_id
        INNER JOIN sys.index_columns ic
            ON i.object_id = ic.object_id AND i.index_id = ic.index_id
        INNER JOIN sys.columns c
            ON ic.object_id = c.object_id AND ic.column_id = c.column_id
        WHERE t.is_ms_shipped = 0
          AND i.is_primary_key = 0
          AND i.is_hypothetical = 0
          AND i.type > 0
          AND i.name IS NOT NULL
        ORDER BY s.name, t.name, i.name, ic.is_included_column, ic.key_ordinal
        """,
    ),
    (
        "check_constraints",
        """
        SELECT OBJECT_SCHEMA_NAME(cc.parent_object_id) AS SchemaName,
               OBJECT_NAME(cc.parent_object_id) AS TableName,
               cc.name AS ConstraintName,
               cc.definition AS Definition,
               cc.is_disabled AS IsDisabled
        FROM sys.check_constraints cc
        WHERE cc.is_ms_shipped = 0
        ORDER BY OBJECT_SCHEMA_NAME(cc.parent_object_id),
                 OBJECT_NAME(cc.parent_object_id),
                 cc.name
        """,
    ),
    (
        "unique_constraints",
        """
        SELECT s.name AS SchemaName,
               t.name AS TableName,
               kc.name AS ConstraintName,
               ic.key_ordinal AS KeyOrdinal,
               c.name AS ColumnName
        FROM sys.key_constraints kc
        INNER JOIN sys.tables t ON kc.parent_object_id = t.object_id
        INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
        INNER JOIN sys.index_columns ic
            ON kc.parent_object_id = ic.object_id
           AND kc.unique_index_id = ic.index_id
        INNER JOIN sys.columns c
            ON ic.object_id = c.object_id AND ic.column_id = c.column_id
        WHERE kc.type = 'UQ'
        ORDER BY s.name, t.name, kc.name, ic.key_ordinal
        """,
    ),
    (
        "default_constraints",
        """
        SELECT OBJECT_SCHEMA_NAME(dc.parent_object_id) AS SchemaName,
               OBJECT_NAME(dc.parent_object_id) AS TableName,
               c.name AS ColumnName,
               dc.name AS ConstraintName,
               dc.definition AS Definition
        FROM sys.default_constraints dc
        INNER JOIN sys.columns c
            ON dc.parent_object_id = c.object_id
           AND dc.parent_column_id = c.column_id
        WHERE dc.is_ms_shipped = 0
        ORDER BY OBJECT_SCHEMA_NAME(dc.parent_object_id),
                 OBJECT_NAME(dc.parent_object_id),
                 c.name
        """,
    ),
    (
        "views",
        """
        SELECT s.name AS SchemaName,
               v.name AS ViewName,
               v.create_date AS CreatedOn,
               v.modify_date AS ModifiedOn,
               m.definition AS Definition
        FROM sys.views v
        INNER JOIN sys.schemas s ON v.schema_id = s.schema_id
        LEFT JOIN sys.sql_modules m ON m.object_id = v.object_id
        WHERE v.is_ms_shipped = 0
        ORDER BY s.name, v.name
        """,
    ),
    (
        "procedures",
        """
        SELECT s.name AS SchemaName,
               p.name AS ProcedureName,
               p.create_date AS CreatedOn,
               p.modify_date AS ModifiedOn,
               m.definition AS Definition
        FROM sys.procedures p
        INNER JOIN sys.schemas s ON p.schema_id = s.schema_id
        LEFT JOIN sys.sql_modules m ON m.object_id = p.object_id
        WHERE p.is_ms_shipped = 0
        ORDER BY s.name, p.name
        """,
    ),
    (
        "functions",
        """
        SELECT s.name AS SchemaName,
               o.name AS FunctionName,
               o.type_desc AS FunctionType,
               o.create_date AS CreatedOn,
               o.modify_date AS ModifiedOn,
               m.definition AS Definition
        FROM sys.objects o
        INNER JOIN sys.schemas s ON o.schema_id = s.schema_id
        LEFT JOIN sys.sql_modules m ON m.object_id = o.object_id
        WHERE o.type IN ('FN', 'IF', 'TF', 'FS', 'FT')
          AND o.is_ms_shipped = 0
        ORDER BY s.name, o.name
        """,
    ),
    (
        "triggers",
        """
        SELECT tr.name AS TriggerName,
               CASE WHEN tr.parent_class = 0 THEN '(database)'
                    ELSE OBJECT_SCHEMA_NAME(tr.parent_id) END AS SchemaName,
               CASE WHEN tr.parent_class = 0 THEN '(database)'
                    ELSE OBJECT_NAME(tr.parent_id) END AS TableName,
               tr.is_disabled AS IsDisabled,
               tr.create_date AS CreatedOn,
               tr.modify_date AS ModifiedOn,
               m.definition AS Definition
        FROM sys.triggers tr
        LEFT JOIN sys.sql_modules m ON m.object_id = tr.object_id
        ORDER BY CASE WHEN tr.parent_class = 0 THEN '(database)'
                      ELSE OBJECT_SCHEMA_NAME(tr.parent_id) END,
                 CASE WHEN tr.parent_class = 0 THEN '(database)'
                      ELSE OBJECT_NAME(tr.parent_id) END,
                 tr.name
        """,
    ),
]


def assert_read_only(sql: str) -> None:
    """Refuse anything that is not a single SELECT statement."""
    stripped = sql.strip()
    if not stripped.upper().startswith("SELECT"):
        raise ValueError("فقط دستور SELECT مجاز است (بازرسی فقط‌خواندنی).")
    body = stripped.rstrip().rstrip(";")
    if ";" in body:
        raise ValueError("چند دستور SQL در یک بازرسی مجاز نیست.")


def run_query(cursor: Any, sql: str) -> dict[str, Any]:
    """Execute one read-only query and return ``{headers, rows}``."""
    assert_read_only(sql)
    cursor.execute(sql)
    headers = [column.name for column in (cursor.description or [])]
    rows = [tuple(row) for row in cursor.fetchall()]
    return {"headers": headers, "rows": rows}


def fetch_structure(conn: Any) -> dict[str, dict[str, Any]]:
    """Run every inspection query on an open connection.

    Returns a mapping of section key -> ``{headers, rows}`` in the same
    order as ``READ_ONLY_QUERIES``.
    """
    structure: dict[str, dict[str, Any]] = {}
    for key, sql in READ_ONLY_QUERIES:
        cursor = conn.cursor()
        try:
            structure[key] = run_query(cursor, sql)
        finally:
            close = getattr(cursor, "close", None)
            if callable(close):
                close()
    return structure
