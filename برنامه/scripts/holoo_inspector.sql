-- ==========================================
-- Holoo Live SQL Monitor
-- SQL Server 2008 Database Inspector
-- READ ONLY — هیچ تغییری در دیتابیس ایجاد نمی‌کند
-- ==========================================
-- اجرا در SSMS: دیتابیس هلو را انتخاب کن، New Query، سپس اجرا (F5).
-- بخش‌های ۱ تا ۸: نسخهٔ اصلی طرح.
-- بخش‌های ۹ تا ۱۲: مکمل برای پوشش کامل مستندات database-full-documentation.md
--                    (Viewها، شاخص‌ها، Constraints، تعداد ردیف‌ها).

-- 1. اطلاعات سرور
SELECT
    @@SERVERNAME AS ServerName,
    @@VERSION AS SQLVersion,
    SERVERPROPERTY('Edition') AS Edition,
    SERVERPROPERTY('ProductVersion') AS ProductVersion,
    DB_NAME() AS CurrentDatabase;

-- 2. اطلاعات دیتابیس
SELECT
    name,
    state_desc,
    recovery_model_desc,
    compatibility_level
FROM sys.databases
WHERE name = DB_NAME();

-- 3. تمام جدول ها
SELECT
    s.name AS SchemaName,
    t.name AS TableName,
    t.create_date,
    t.modify_date
FROM sys.tables t
INNER JOIN sys.schemas s
    ON t.schema_id = s.schema_id
ORDER BY t.name;

-- 4. تمام ستون ها
SELECT
    t.name AS TableName,
    c.name AS ColumnName,
    ty.name AS DataType,
    c.max_length,
    c.precision,
    c.scale,
    c.is_nullable,
    c.is_identity
FROM sys.tables t
INNER JOIN sys.columns c
    ON t.object_id = c.object_id
INNER JOIN sys.types ty
    ON c.user_type_id = ty.user_type_id
ORDER BY t.name, c.column_id;

-- 5. کلیدهای اصلی
SELECT
    t.name AS TableName,
    c.name AS PrimaryKeyColumn,
    i.name AS IndexName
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

-- 6. ارتباط جداول
SELECT
    fk.name AS ForeignKeyName,
    OBJECT_NAME(fk.parent_object_id) AS SourceTable,
    COL_NAME(
        fkc.parent_object_id,
        fkc.parent_column_id
    ) AS SourceColumn,
    OBJECT_NAME(fk.referenced_object_id) AS TargetTable,
    COL_NAME(
        fkc.referenced_object_id,
        fkc.referenced_column_id
    ) AS TargetColumn
FROM sys.foreign_keys fk
INNER JOIN sys.foreign_key_columns fkc
    ON fk.object_id = fkc.constraint_object_id;

-- 7. Trigger های موجود
SELECT
    name,
    OBJECT_NAME(parent_id) AS TableName,
    is_disabled
FROM sys.triggers;

-- 8. Stored Procedures
SELECT
    name,
    create_date,
    modify_date
FROM sys.procedures
ORDER BY name;

-- ==========================================
-- مکمل (طبق فهرست مستندات database-full-documentation.md)
-- ==========================================

-- 9. View ها
SELECT
    s.name AS SchemaName,
    v.name AS ViewName,
    v.create_date,
    v.modify_date
FROM sys.views v
INNER JOIN sys.schemas s
    ON v.schema_id = s.schema_id
ORDER BY v.name;

-- 10. شاخص ها
SELECT
    t.name AS TableName,
    i.name AS IndexName,
    i.type_desc AS IndexType,
    i.is_unique,
    i.is_primary_key,
    i.is_unique_constraint
FROM sys.indexes i
INNER JOIN sys.tables t
    ON i.object_id = t.object_id
WHERE i.index_id > 0
ORDER BY t.name, i.name;

-- 11. محدودیت ها (CHECK / UNIQUE / PRIMARY KEY / DEFAULT)
SELECT
    t.name AS TableName,
    c.name AS ConstraintName,
    c.type_desc AS ConstraintType
FROM sys.check_constraints c
INNER JOIN sys.tables t
    ON c.parent_object_id = t.object_id
UNION ALL
SELECT
    t.name,
    c.name,
    c.type_desc
FROM sys.key_constraints c
INNER JOIN sys.tables t
    ON c.parent_object_id = t.object_id
ORDER BY 1, 3, 2;

SELECT
    OBJECT_NAME(parent_object_id) AS TableName,
    name AS DefaultConstraintName,
    definition
FROM sys.default_constraints
ORDER BY 1, 2;

-- 12. تعداد تقریبی ردیف هر جدول
SELECT
    s.name AS SchemaName,
    t.name AS TableName,
    SUM(p.rows) AS ApproxRowCount
FROM sys.tables t
INNER JOIN sys.schemas s
    ON t.schema_id = s.schema_id
LEFT JOIN sys.partitions p
    ON p.object_id = t.object_id
    AND p.index_id IN (0, 1)
GROUP BY s.name, t.name
ORDER BY s.name, t.name;
