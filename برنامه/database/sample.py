"""Synthetic Holoo-like snapshot used for demos and self-tests.

This lets the documentation engine be exercised without a live SQL
Server. The structure mirrors the output of
``sql/holoo_full_inspector.sql`` so the generator code path is
identical to the real one.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

PROJECT = "Holoo Live SQL Monitor"
SOFTWARE = "Holoo"


def build_demo_snapshot() -> dict[str, Any]:
    generated_at = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    return {
        "project": PROJECT,
        "software": SOFTWARE,
        "generated_at": generated_at,
        "source": "demo (synthetic Holoo-like data)",
        "sections": {
            "server_info": {"label": "Server information", "rows": [{
                "ServerName": "HOLOO-SRV\\SQLEXPRESS",
                "SQLVersion": "Microsoft SQL Server 2008 R2 (SP2) ...",
                "Edition": "Standard Edition",
                "ProductVersion": "10.50.6000.34",
                "ProductLevel": "SP2",
                "CurrentDatabase": "HolooAccounting",
            }]},
            "database_info": {"label": "Database information", "rows": [{
                "name": "HolooAccounting",
                "state_desc": "ONLINE",
                "recovery_model_desc": "SIMPLE",
                "compatibility_level": 100,
                "create_date": "2021-03-11 09:12:00",
                "Collation": "SQL_Latin1_General_CP1_CI_AS",
            }]},
            "tables": {"label": "Tables", "rows": [
                {"SchemaName": "dbo", "TableName": "Hesabha", "RowCount": 1540, "ModifyDate": "2024-01-02 10:00:00"},
                {"SchemaName": "dbo", "TableName": "Ashkhas", "RowCount": 320, "ModifyDate": "2024-01-02 10:00:00"},
                {"SchemaName": "dbo", "TableName": "Kala", "RowCount": 8750, "ModifyDate": "2024-01-02 10:00:00"},
                {"SchemaName": "dbo", "TableName": "FactorH", "RowCount": 22100, "ModifyDate": "2024-01-02 10:00:00"},
                {"SchemaName": "dbo", "TableName": "FactorB", "RowCount": 198000, "ModifyDate": "2024-01-02 10:00:00"},
                {"SchemaName": "dbo", "TableName": "FactHesabdari", "RowCount": 540000, "ModifyDate": "2024-01-02 10:00:00"},
            ]},
            "columns": {"label": "Columns", "rows": [
                {"TableName": "Hesabha", "ColumnName": "HesabID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 1},
                {"TableName": "Hesabha", "ColumnName": "Code", "DataType": "nvarchar", "MaxLength": 40, "Precision": 0, "Scale": 0, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "Hesabha", "ColumnName": "Name", "DataType": "nvarchar", "MaxLength": 200, "Precision": 0, "Scale": 0, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "Ashkhas", "ColumnName": "AshkhasID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 1},
                {"TableName": "Ashkhas", "ColumnName": "Name", "DataType": "nvarchar", "MaxLength": 200, "Precision": 0, "Scale": 0, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "Ashkhas", "ColumnName": "Mobile", "DataType": "nvarchar", "MaxLength": 20, "Precision": 0, "Scale": 0, "IsNullable": 1, "IsIdentity": 0},
                {"TableName": "FactorH", "ColumnName": "FactorID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 1},
                {"TableName": "FactorH", "ColumnName": "AshkhasID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 1, "IsIdentity": 0},
                {"TableName": "FactorH", "ColumnName": "Date", "DataType": "datetime", "MaxLength": 8, "Precision": 23, "Scale": 3, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "FactorB", "ColumnName": "FactorBID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 1},
                {"TableName": "FactorB", "ColumnName": "FactorID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "FactorB", "ColumnName": "KalaID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "FactorB", "ColumnName": "Qty", "DataType": "decimal", "MaxLength": 9, "Precision": 18, "Scale": 3, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "FactHesabdari", "ColumnName": "RowID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 1},
                {"TableName": "FactHesabdari", "ColumnName": "HesabID", "DataType": "int", "MaxLength": 4, "Precision": 10, "Scale": 0, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "FactHesabdari", "ColumnName": "Bed", "DataType": "decimal", "MaxLength": 9, "Precision": 18, "Scale": 2, "IsNullable": 0, "IsIdentity": 0},
                {"TableName": "FactHesabdari", "ColumnName": "Bes", "DataType": "decimal", "MaxLength": 9, "Precision": 18, "Scale": 2, "IsNullable": 0, "IsIdentity": 0},
            ]},
            "primary_keys": {"label": "Primary keys", "rows": [
                {"TableName": "Hesabha", "PrimaryKeyColumn": "HesabID", "IndexName": "PK_Hesabha", "KeyOrdinal": 1},
                {"TableName": "Ashkhas", "PrimaryKeyColumn": "AshkhasID", "IndexName": "PK_Ashkhas", "KeyOrdinal": 1},
                {"TableName": "FactorH", "PrimaryKeyColumn": "FactorID", "IndexName": "PK_FactorH", "KeyOrdinal": 1},
                {"TableName": "FactorB", "PrimaryKeyColumn": "FactorBID", "IndexName": "PK_FactorB", "KeyOrdinal": 1},
                {"TableName": "FactHesabdari", "PrimaryKeyColumn": "RowID", "IndexName": "PK_FactHesabdari", "KeyOrdinal": 1},
            ]},
            "foreign_keys": {"label": "Foreign keys", "rows": [
                {"ForeignKeyName": "FK_FactorH_Ashkhas", "SourceTable": "FactorH", "SourceColumn": "AshkhasID", "TargetTable": "Ashkhas", "TargetColumn": "AshkhasID"},
                {"ForeignKeyName": "FK_FactorB_FactorH", "SourceTable": "FactorB", "SourceColumn": "FactorID", "TargetTable": "FactorH", "TargetColumn": "FactorID"},
                {"ForeignKeyName": "FK_FactorB_Kala", "SourceTable": "FactorB", "SourceColumn": "KalaID", "TargetTable": "Kala", "TargetColumn": "KalaID"},
                {"ForeignKeyName": "FK_FactHesabdari_Hesabha", "SourceTable": "FactHesabdari", "SourceColumn": "HesabID", "TargetTable": "Hesabha", "TargetColumn": "HesabID"},
            ]},
            "triggers": {"label": "Triggers", "rows": []},
            "procedures": {"label": "Procedures", "rows": [
                {"SchemaName": "dbo", "Name": "sp_SaveFactor", "CreateDate": "2022-05-01 00:00:00", "ModifyDate": "2023-08-10 00:00:00"},
            ]},
            "views": {"label": "Views", "rows": [
                {"SchemaName": "dbo", "Name": "v_FactorRemaining", "CreateDate": "2022-05-01 00:00:00", "ModifyDate": "2023-08-10 00:00:00"},
            ]},
            "functions": {"label": "Functions", "rows": []},
            "indexes": {"label": "Indexes", "rows": [
                {"TableName": "FactorB", "IndexName": "IX_FactorB_FactorID", "TypeDesc": "NONCLUSTERED", "IsUnique": 0, "ColumnName": "FactorID", "IsIncluded": 0, "KeyOrdinal": 1},
                {"TableName": "FactHesabdari", "IndexName": "IX_FactHesabdari_HesabID", "TypeDesc": "NONCLUSTERED", "IsUnique": 0, "ColumnName": "HesabID", "IsIncluded": 0, "KeyOrdinal": 1},
            ]},
            "constraints": {"label": "Constraints", "rows": [
                {"ConstraintType": "DEFAULT", "TableName": "FactorH", "ConstraintName": "DF_FactorH_Date", "Definition": "(getdate())"},
                {"ConstraintType": "CHECK", "TableName": "FactorB", "ConstraintName": "CK_FactorB_Qty", "Definition": "([Qty]>(0))"},
            ]},
        },
    }
