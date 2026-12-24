-- ============================================================
-- Holoo Live SQL Monitor
-- SQL Server 2008 Database Inspector  —  READ ONLY
-- ============================================================
-- این اسکریپت فقط SELECT اجرا می‌کند و هیچ تغییری در دیتابیس
-- ایجاد نمی‌کند. برای SSMS: هر بخش با شماره جدا شده است؛
-- می‌توانید هر بخش را جداگانه اجرا و نتیجه را کپی کنید.
-- معادل خودکار این اسکریپت: python inspect_db.py --help
-- ============================================================

-- -----------------------------------------
-- 1. اطلاعات سرور
-- -----------------------------------------
SELECT @@SERVERNAME AS ServerName,
       @@VERSION AS SQLVersion,
       CAST(SERVERPROPERTY('Edition') AS nvarchar(128)) AS Edition,
       CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(30)) AS ProductVersion,
       CAST(SERVERPROPERTY('ProductLevel') AS nvarchar(30)) AS ProductLevel,
       DB_NAME() AS CurrentDatabase;

-- -----------------------------------------
-- 2. اطلاعات دیتابیس جاری
-- -----------------------------------------
SELECT database_id AS DatabaseId,
       name AS DatabaseName,
       state_desc AS State,
       recovery_model_desc AS RecoveryModel,
       compatibility_level AS CompatibilityLevel,
       collation_name AS Collation
FROM sys.databases
WHERE name = DB_NAME();

-- -----------------------------------------
-- 3. تمام جدول‌ها (تعداد ردیف تقریبی از متادیتا)
-- -----------------------------------------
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
ORDER BY s.name, t.name;

-- -----------------------------------------
-- 4. تمام ستون‌ها
-- -----------------------------------------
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
ORDER BY s.name, t.name, c.column_id;

-- -----------------------------------------
-- 5. کلیدهای اصلی
-- -----------------------------------------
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
ORDER BY s.name, t.name, ic.key_ordinal;

-- -----------------------------------------
-- 6. کلیدهای خارجی / ارتباط جداول
-- -----------------------------------------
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
ORDER BY fk.name, fkc.constraint_column_id;

-- -----------------------------------------
-- 7. ایندکس‌ها (به‌جز کلید اصلی)
-- -----------------------------------------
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
ORDER BY s.name, t.name, i.name, ic.is_included_column, ic.key_ordinal;

-- -----------------------------------------
-- 8.1 محدودیت‌های CHECK
-- -----------------------------------------
SELECT OBJECT_SCHEMA_NAME(cc.parent_object_id) AS SchemaName,
       OBJECT_NAME(cc.parent_object_id) AS TableName,
       cc.name AS ConstraintName,
       cc.definition AS Definition,
       cc.is_disabled AS IsDisabled
FROM sys.check_constraints cc
WHERE cc.is_ms_shipped = 0
ORDER BY OBJECT_SCHEMA_NAME(cc.parent_object_id),
         OBJECT_NAME(cc.parent_object_id),
         cc.name;

-- -----------------------------------------
-- 8.2 محدودیت‌های UNIQUE
-- -----------------------------------------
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
ORDER BY s.name, t.name, kc.name, ic.key_ordinal;

-- -----------------------------------------
-- 8.3 محدودیت‌های DEFAULT
-- -----------------------------------------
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
         c.name;

-- -----------------------------------------
-- 9. Viewها
-- -----------------------------------------
SELECT s.name AS SchemaName,
       v.name AS ViewName,
       v.create_date AS CreatedOn,
       v.modify_date AS ModifiedOn,
       m.definition AS Definition
FROM sys.views v
INNER JOIN sys.schemas s ON v.schema_id = s.schema_id
LEFT JOIN sys.sql_modules m ON m.object_id = v.object_id
WHERE v.is_ms_shipped = 0
ORDER BY s.name, v.name;

-- -----------------------------------------
-- 10. Stored Procedureها
-- -----------------------------------------
SELECT s.name AS SchemaName,
       p.name AS ProcedureName,
       p.create_date AS CreatedOn,
       p.modify_date AS ModifiedOn,
       m.definition AS Definition
FROM sys.procedures p
INNER JOIN sys.schemas s ON p.schema_id = s.schema_id
LEFT JOIN sys.sql_modules m ON m.object_id = p.object_id
WHERE p.is_ms_shipped = 0
ORDER BY s.name, p.name;

-- -----------------------------------------
-- 11. Functionها
-- -----------------------------------------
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
ORDER BY s.name, o.name;

-- -----------------------------------------
-- 12. Triggerها
-- -----------------------------------------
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
         tr.name;
