-- ==========================================================
-- Holoo Live SQL Monitor
-- SQL Server 2008 Database Inspector  (READ ONLY)
-- ==========================================================
--
-- This script NEVER writes, alters or deletes anything.
-- It only reads system catalogue views.
--
-- HOW TO RUN
--   1. In SSMS, right-click your Holoo database and choose "New Query".
--   2. Make sure the Holoo database is selected in the toolbar
--      (the queries use DB_NAME() = current database).
--   3. Paste this whole file and press Execute (F5).
--   4. Send the output back (copy the result grid, or use
--      "Results to Text" / save as .sql result) so the
--      documentation engine can build the Markdown files.
--
-- All queries are compatible with SQL Server 2008 / 2008 R2.
-- ==========================================================

SET NOCOUNT ON;
GO

-- 1. Server information
SELECT
    @@SERVERNAME                                             AS ServerName,
    @@VERSION                                                AS SQLVersion,
    SERVERPROPERTY('Edition')                                AS Edition,
    SERVERPROPERTY('ProductVersion')                         AS ProductVersion,
    SERVERPROPERTY('ProductLevel')                           AS ProductLevel,
    DB_NAME()                                                AS CurrentDatabase;
GO

-- 2. Database information
SELECT
    name,
    state_desc,
    recovery_model_desc,
    compatibility_level,
    create_date,
    COLLATION_NAME                                           AS Collation
FROM sys.databases
WHERE name = DB_NAME();
GO

-- 3. All tables (with an approximate row count)
SELECT
    s.name                                                   AS SchemaName,
    t.name                                                   AS TableName,
    t.create_date                                            AS CreateDate,
    t.modify_date                                            AS ModifyDate,
    SUM(p.rows)                                              AS RowCount
FROM sys.tables t
INNER JOIN sys.schemas s
    ON t.schema_id = s.schema_id
LEFT JOIN sys.partitions p
    ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY s.name, t.name, t.create_date, t.modify_date
ORDER BY t.name;
GO

-- 4. All columns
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
INNER JOIN sys.columns c
    ON t.object_id = c.object_id
INNER JOIN sys.types ty
    ON c.user_type_id = ty.user_type_id
ORDER BY t.name, c.column_id;
GO

-- 5. Primary keys
SELECT
    t.name                                                   AS TableName,
    c.name                                                   AS PrimaryKeyColumn,
    i.name                                                   AS IndexName,
    ic.key_ordinal                                           AS KeyOrdinal
FROM sys.tables t
INNER JOIN sys.indexes i
    ON t.object_id = i.object_id
INNER JOIN sys.index_columns ic
    ON i.object_id = ic.object_id
   AND i.index_id = ic.index_id
INNER JOIN sys.columns c
    ON ic.object_id = c.object_id
   AND ic.column_id = c.column_id
WHERE i.is_primary_key = 1
ORDER BY t.name, ic.key_ordinal;
GO

-- 6. Table relationships (foreign keys)
SELECT
    fk.name                                                  AS ForeignKeyName,
    OBJECT_NAME(fk.parent_object_id)                         AS SourceTable,
    COL_NAME(fkc.parent_object_id, fkc.parent_column_id)     AS SourceColumn,
    OBJECT_NAME(fk.referenced_object_id)                     AS TargetTable,
    COL_NAME(fkc.referenced_object_id, fkc.referenced_column_id) AS TargetColumn
FROM sys.foreign_keys fk
INNER JOIN sys.foreign_key_columns fkc
    ON fk.object_id = fkc.constraint_object_id
ORDER BY fk.name;
GO

-- 7. Triggers
SELECT
    tr.name                                                  AS Name,
    COALESCE(OBJECT_NAME(tr.parent_id), '(database-level)')   AS TableName,
    tr.is_disabled                                           AS IsDisabled,
    tr.is_instead_of_trigger                                 AS IsInsteadOf
FROM sys.triggers tr
ORDER BY tr.name;
GO

-- 8. Stored procedures
SELECT
    s.name                                                   AS SchemaName,
    p.name                                                   AS Name,
    p.create_date                                            AS CreateDate,
    p.modify_date                                            AS ModifyDate
FROM sys.procedures p
INNER JOIN sys.schemas s
    ON p.schema_id = s.schema_id
ORDER BY p.name;
GO

-- 9. Views
SELECT
    s.name                                                   AS SchemaName,
    o.name                                                   AS Name,
    o.create_date                                            AS CreateDate,
    o.modify_date                                            AS ModifyDate
FROM sys.objects o
INNER JOIN sys.schemas s
    ON o.schema_id = s.schema_id
WHERE o.type = 'V'
ORDER BY o.name;
GO

-- 10. Functions
SELECT
    s.name                                                   AS SchemaName,
    o.name                                                   AS Name,
    o.type_desc                                              AS FunctionType,
    o.create_date                                            AS CreateDate,
    o.modify_date                                            AS ModifyDate
FROM sys.objects o
INNER JOIN sys.schemas s
    ON o.schema_id = s.schema_id
WHERE o.type IN ('FN', 'IF', 'TF', 'FS', 'FT')
ORDER BY o.name;
GO

-- 11. Indexes (excluding primary keys and unique constraints)
SELECT
    t.name                                                   AS TableName,
    i.name                                                   AS IndexName,
    i.type_desc                                              AS TypeDesc,
    i.is_unique                                              AS IsUnique,
    c.name                                                   AS ColumnName,
    ic.is_included_column                                    AS IsIncluded,
    ic.key_ordinal                                           AS KeyOrdinal
FROM sys.tables t
INNER JOIN sys.indexes i
    ON t.object_id = i.object_id
INNER JOIN sys.index_columns ic
    ON i.object_id = ic.object_id
   AND i.index_id = ic.index_id
INNER JOIN sys.columns c
    ON ic.object_id = c.object_id
   AND ic.column_id = c.column_id
WHERE i.is_primary_key = 0
  AND i.is_unique_constraint = 0
  AND i.name IS NOT NULL
ORDER BY t.name, i.name, ic.key_ordinal, ic.index_column_id;
GO

-- 12. CHECK / DEFAULT constraints
SELECT
    'CHECK'                                                  AS ConstraintType,
    OBJECT_NAME(cc.parent_object_id)                         AS TableName,
    cc.name                                                  AS ConstraintName,
    cc.definition                                            AS Definition
FROM sys.check_constraints cc
UNION ALL
SELECT
    'DEFAULT'                                                AS ConstraintType,
    OBJECT_NAME(dc.parent_object_id)                         AS TableName,
    dc.name                                                  AS ConstraintName,
    dc.definition                                            AS Definition
FROM sys.default_constraints dc
ORDER BY TableName, ConstraintType, ConstraintName;
GO
