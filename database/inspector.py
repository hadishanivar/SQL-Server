"""SQL Server 2008 schema inspector for Holoo Live SQL Monitor.

Executes a READ-ONLY catalogue query set and returns a structured
``snapshot``. The snapshot can be produced live (via pyodbc against a
real SQL Server) or loaded from a JSON file that the user pasted /
exported from SSMS.

Design rule (project principle #1): this module NEVER writes to,
alters or deletes data in the target database. Every statement is a
SELECT against system catalogue views.
"""
from __future__ import annotations

import datetime as _dt
import json
from typing import Any

PROJECT = "Holoo Live SQL Monitor"
SOFTWARE = "Holoo"

# (key, human label, sql) -- every statement is SELECT only.
INSPECTOR_QUERIES: list[tuple[str, str, str]] = [
    ("server_info", "Server information", """
SELECT
    @@SERVERNAME                                             AS ServerName,
    @@VERSION                                                AS SQLVersion,
    SERVERPROPERTY('Edition')                                AS Edition,
    SERVERPROPERTY('ProductVersion')                         AS ProductVersion,
    SERVERPROPERTY('ProductLevel')                           AS ProductLevel,
    DB_NAME()                                                AS CurrentDatabase;
"""),
    ("database_info", "Database information", """
SELECT
    name,
    state_desc,
    recovery_model_desc,
    compatibility_level,
    create_date,
    COLLATION_NAME                                           AS Collation
FROM sys.databases
WHERE name = DB_NAME();
"""),
    ("tables", "Tables", """
SELECT
    s.name                                                   AS SchemaName,
    t.name                                                   AS TableName,
    t.create_date                                            AS CreateDate,
    t.modify_date                                            AS ModifyDate,
    SUM(p.rows)                                              AS RowCount
FROM sys.tables t
INNER JOIN sys.schemas s ON t.schema_id = s.schema_id
LEFT JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY s.name, t.name, t.create_date, t.modify_date
ORDER BY t.name;
"""),
    ("columns", "Columns", """
SELECT
    t.name                                                   AS TableName,
    c.name                                                   AS ColumnName,
    ty.name                                                  AS DataType,
    c.max_length                                             AS MaxLength,
    c.precision                                              AS Precision,
    c.scale                                                  AS Scale,
    c.is_nullable                                            AS IsNullable,
    c.is_identity                                            AS IsIdentity
FROM sys.tables t
INNER JOIN sys.columns c ON t.object_id = c.object_id
INNER JOIN sys.types ty ON c.user_type_id = ty.user_type_id
ORDER BY t.name, c.column_id;
"""),
    ("primary_keys", "Primary keys", """
SELECT
    t.name                                                   AS TableName,
    c.name                                                   AS PrimaryKeyColumn,
    i.name                                                   AS IndexName,
    ic.key_ordinal                                           AS KeyOrdinal
FROM sys.tables t
INNER JOIN sys.indexes i ON t.object_id = i.object_id
INNER JOIN sys.index_columns ic ON i.object_id = ic.object_id AND i.index_id = ic.index_id
INNER JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
WHERE i.is_primary_key = 1
ORDER BY t.name, ic.key_ordinal;
"""),
    ("foreign_keys", "Foreign keys", """
SELECT
    fk.name                                                  AS ForeignKeyName,
    OBJECT_NAME(fk.parent_object_id)                         AS SourceTable,
    COL_NAME(fkc.parent_object_id, fkc.parent_column_id)     AS SourceColumn,
    OBJECT_NAME(fk.referenced_object_id)                     AS TargetTable,
    COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS TargetColumn
FROM sys.foreign_keys fk
INNER JOIN sys.foreign_key_columns fkc ON fk.object_id = fkc.constraint_object_id
ORDER BY fk.name;
"""),
    ("triggers", "Triggers", """
SELECT
    tr.name                                                  AS Name,
    COALESCE(OBJECT_NAME(tr.parent_id), '(database-level)')   AS TableName,
    tr.is_disabled                                           AS IsDisabled,
    tr.is_instead_of_trigger                                 AS IsInsteadOf
FROM sys.triggers tr
ORDER BY tr.name;
"""),
    ("procedures", "Procedures", """
SELECT
    s.name                                                   AS SchemaName,
    p.name                                                   AS Name,
    p.create_date                                            AS CreateDate,
    p.modify_date                                            AS ModifyDate
FROM sys.procedures p
INNER JOIN sys.schemas s ON p.schema_id = s.schema_id
ORDER BY p.name;
"""),
    ("views", "Views", """
SELECT
    s.name                                                   AS SchemaName,
    o.name                                                   AS Name,
    o.create_date                                            AS CreateDate,
    o.modify_date                                            AS ModifyDate
FROM sys.objects o
INNER JOIN sys.schemas s ON o.schema_id = s.schema_id
WHERE o.type = 'V'
ORDER BY o.name;
"""),
    ("functions", "Functions", """
SELECT
    s.name                                                   AS SchemaName,
    o.name                                                   AS Name,
    o.type_desc                                              AS FunctionType,
    o.create_date                                            AS CreateDate,
    o.modify_date                                            AS ModifyDate
FROM sys.objects o
INNER JOIN sys.schemas s ON o.schema_id = s.schema_id
WHERE o.type IN ('FN', 'IF', 'TF', 'FS', 'FT')
ORDER BY o.name;
"""),
    ("indexes", "Indexes", """
SELECT
    t.name                                                   AS TableName,
    i.name                                                   AS IndexName,
    i.type_desc                                              AS TypeDesc,
    i.is_unique                                              AS IsUnique,
    c.name                                                   AS ColumnName,
    ic.is_included_column                                    AS IsIncluded,
    ic.key_ordinal                                           AS KeyOrdinal
FROM sys.tables t
INNER JOIN sys.indexes i ON t.object_id = i.object_id
INNER JOIN sys.index_columns ic ON i.object_id = ic.object_id AND i.index_id = ic.index_id
INNER JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
WHERE i.is_primary_key = 0 AND i.is_unique_constraint = 0 AND i.name IS NOT NULL
ORDER BY t.name, i.name, ic.key_ordinal, ic.index_column_id;
"""),
    ("constraints", "Constraints", """
SELECT 'CHECK' AS ConstraintType,
       OBJECT_NAME(cc.parent_object_id)                      AS TableName,
       cc.name                                               AS ConstraintName,
       cc.definition                                         AS Definition
FROM sys.check_constraints cc
UNION ALL
SELECT 'DEFAULT' AS ConstraintType,
       OBJECT_NAME(dc.parent_object_id)                      AS TableName,
       dc.name                                               AS ConstraintName,
       dc.definition                                         AS Definition
FROM sys.default_constraints dc
ORDER BY TableName, ConstraintType, ConstraintName;
"""),
]


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return f"<binary {len(value)} bytes>"
    return value


def _rows_to_dicts(cursor) -> list[dict[str, Any]]:
    if cursor.description is None:
        return []
    cols = [c[0] for c in cursor.description]
    out: list[dict[str, Any]] = []
    for row in cursor.fetchall():
        out.append({cols[i]: _clean(row[i]) for i in range(len(cols))})
    return out


def run_inspection(conn, generated_at: str | None = None) -> dict[str, Any]:
    """Run the full READ-ONLY catalogue query set against ``conn``."""
    cur = conn.cursor()
    sections: dict[str, Any] = {}
    for key, label, sql in INSPECTOR_QUERIES:
        entry = {"label": label, "rows": [], "error": None}
        try:
            cur.execute(sql)
            entry["rows"] = _rows_to_dicts(cur)
        except Exception as exc:  # one failing section must not abort the rest
            entry["error"] = str(exc)
        sections[key] = entry
    return {
        "project": PROJECT,
        "software": SOFTWARE,
        "generated_at": generated_at or _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "source": "live",
        "sections": sections,
    }


def build_connection_string(
    server: str,
    database: str = "master",
    *,
    instance: str | None = None,
    port: str | None = None,
    auth: str = "sql",
    username: str | None = None,
    password: str | None = None,
    driver: str = "ODBC Driver 17 for SQL Server",
    encrypt: bool = True,
) -> str:
    def esc(v: Any) -> str:
        return "{" + str(v).replace("}", "}}") + "}"

    srv = server.strip()
    if instance:
        srv = f"{srv}\\{instance.strip()}"
    elif port:
        srv = f"{srv},{int(port)}"
    parts = [
        f"DRIVER={esc(driver)}",
        f"SERVER={esc(srv)}",
        f"DATABASE={esc(database)}",
        f"Encrypt={'yes' if encrypt else 'no'}",
        "TrustServerCertificate=yes",
        "Connection Timeout=8",
    ]
    if auth == "windows":
        parts.append("Trusted_Connection=yes")
    else:
        parts.extend([f"UID={esc(username)}", f"PWD={esc(password)}"])
    return ";".join(parts) + ";"


def connect(server: str, database: str = "master", **kwargs: Any):
    import pyodbc

    return pyodbc.connect(build_connection_string(server, database, **kwargs), autocommit=False)


def live_inspect(server: str, database: str = "master", **kwargs: Any) -> dict[str, Any]:
    """Open a connection, run the inspection, and close the connection."""
    conn = connect(server, database, **kwargs)
    try:
        return run_inspection(conn)
    finally:
        conn.close()


def snapshot_to_json(snapshot: dict[str, Any], path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(snapshot, fh, ensure_ascii=False, indent=2, default=str)


def snapshot_from_json(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)
