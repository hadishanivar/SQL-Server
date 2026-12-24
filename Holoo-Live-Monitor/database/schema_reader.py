"""تبدیل خروجی خام بازرسی به مدل ساختاری دیتابیس.

مدل‌ها (DatabaseSchema/Table/Column) زبان مشترک بین بازرسی،
نمای رابط گرافیکی و مستندساز هستند.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Column:
    name: str
    data_type: str
    max_length: int = 0
    precision: int = 0
    scale: int = 0
    nullable: bool = True
    identity: bool = False
    is_primary_key: bool = False

    @property
    def type_display(self) -> str:
        if self.data_type in ("varchar", "nvarchar", "varbinary", "char", "nchar"):
            if self.max_length == -1:
                return f"{self.data_type}(max)"
            # nvarchar/nchar دو بایتی‌اند
            divisor = 2 if self.data_type.startswith("n") else 1
            length = self.max_length // divisor if divisor else self.max_length
            return f"{self.data_type}({length})"
        if self.data_type in ("decimal", "numeric"):
            return f"{self.data_type}({self.precision},{self.scale})"
        return self.data_type


@dataclass
class ForeignKey:
    name: str
    source_table: str
    source_column: str
    target_table: str
    target_column: str


@dataclass
class Table:
    schema: str
    name: str
    columns: list[Column] = field(default_factory=list)
    primary_key: list[str] = field(default_factory=list)
    foreign_keys: list[ForeignKey] = field(default_factory=list)
    approximate_row_count: int | None = None
    create_date: str | None = None
    modify_date: str | None = None

    @property
    def full_name(self) -> str:
        return f"{self.schema}.{self.name}"

    def column(self, name: str) -> Column | None:
        return next((c for c in self.columns if c.name == name), None)


@dataclass
class DatabaseSchema:
    database_name: str
    server_name: str = ""
    sql_version: str = ""
    edition: str = ""
    compatibility_level: str = ""
    checked_at: str = ""
    tables: list[Table] = field(default_factory=list)
    views: list[dict[str, Any]] = field(default_factory=list)
    procedures: list[dict[str, Any]] = field(default_factory=list)
    triggers: list[dict[str, Any]] = field(default_factory=list)
    indexes: list[dict[str, Any]] = field(default_factory=list)
    constraints: list[dict[str, Any]] = field(default_factory=list)
    defaults: list[dict[str, Any]] = field(default_factory=list)

    def table(self, name: str) -> Table | None:
        return next((t for t in self.tables if t.name == name), None)

    @property
    def table_names(self) -> list[str]:
        return [t.name for t in self.tables]


def build_schema(report: dict[str, Any]) -> DatabaseSchema:
    """ساخت مدل از خروجی Inspector.full_report()."""
    server = (report.get("server_info") or [{}])[0]
    db_info = (report.get("database_info") or [{}])[0]

    schema = DatabaseSchema(
        database_name=db_info.get("name") or server.get("CurrentDatabase") or "",
        server_name=server.get("ServerName", ""),
        sql_version=server.get("SQLVersion", ""),
        edition=server.get("Edition", ""),
        compatibility_level=str(db_info.get("compatibility_level", "")),
        checked_at=report.get("checked_at", ""),
        views=report.get("views", []),
        procedures=report.get("procedures", []),
        triggers=report.get("triggers", []),
        indexes=report.get("indexes", []),
        constraints=report.get("constraints", []),
        defaults=report.get("defaults", []),
    )

    # جدول‌ها
    tables: dict[str, Table] = {}
    for row in report.get("tables", []):
        table = Table(
            schema=row.get("SchemaName", "dbo"),
            name=row["TableName"],
            create_date=str(row.get("create_date") or "") or None,
            modify_date=str(row.get("modify_date") or "") or None,
        )
        tables[table.name] = table
        schema.tables.append(table)

    # ستون‌ها
    pk_lookup: dict[str, set[str]] = {}
    for row in report.get("primary_keys", []):
        pk_lookup.setdefault(row["TableName"], set()).add(row["PrimaryKeyColumn"])

    for row in report.get("columns", []):
        table = tables.get(row["TableName"])
        if table is None:
            continue
        column = Column(
            name=row["ColumnName"],
            data_type=row["DataType"],
            max_length=row.get("max_length", 0),
            precision=row.get("precision", 0),
            scale=row.get("scale", 0),
            nullable=bool(row.get("is_nullable")),
            identity=bool(row.get("is_identity")),
            is_primary_key=row["ColumnName"] in pk_lookup.get(row["TableName"], set()),
        )
        table.columns.append(column)
        if column.is_primary_key:
            table.primary_key.append(column.name)

    # کلیدهای خارجی
    for row in report.get("foreign_keys", []):
        fk = ForeignKey(
            name=row.get("ForeignKeyName", ""),
            source_table=row.get("SourceTable", ""),
            source_column=row.get("SourceColumn", ""),
            target_table=row.get("TargetTable", ""),
            target_column=row.get("TargetColumn", ""),
        )
        source = tables.get(fk.source_table)
        if source is not None:
            source.foreign_keys.append(fk)

    # تعداد ردیف‌ها
    for row in report.get("row_counts", []):
        table = tables.get(row["TableName"])
        if table is not None:
            table.approximate_row_count = int(row.get("ApproxRowCount") or 0)

    return schema
