"""تولید مستندات کل دیتابیس — database-full-documentation.md

طبق طرح، هر بار که دیتابیس بررسی شود این سند ساخته می‌شود شامل:
نام دیتابیس، نسخه SQL Server، جدول‌ها، ستون‌ها، کلیدها، ارتباطات،
Viewها، Procedureها، Triggerها، شاخص‌ها، محدودیت‌ها و زمان آخرین بررسی.

فقط اطلاعات واقعیِ خروجی بازرسی ثبت می‌شود؛ بخش‌های خالی «موردی ثبت نشده»
می‌گویند و هرگز دادهٔ حدسی وارد جدول‌ها نمی‌شود.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from core.config import (
    CONFIDENCE_VERIFIED,
    DOCUMENTATION_VERSION,
    OUTPUT_DATABASE_DIR,
    PROJECT_NAME,
    SOFTWARE_NAME,
    TEMPLATES_DIR,
)
from database.relationship_reader import RelationshipMap, build_relationship_map
from database.schema_reader import DatabaseSchema, Table
from documentation.markdown_generator import (
    bullet_list,
    confidence_badge,
    frontmatter,
    md_table,
    render,
)

DATABASE_DOC_NAME = "database-full-documentation.md"
RELATIONSHIPS_DOC_NAME = "relationships.md"

_TEMPLATE_PATH = TEMPLATES_DIR / "database.md"


def _columns_table(table: Table) -> str:
    rows = [
        (
            col.name,
            col.type_display,
            "بله" if col.is_primary_key else "",
            "بله" if col.identity else "",
            "بله" if col.nullable else "خیر",
        )
        for col in table.columns
    ]
    return md_table(["ستون", "نوع داده", "کلید اصلی", "Identity", "قابل NULL"], rows)


def _tables_section(schema: DatabaseSchema) -> str:
    if not schema.tables:
        return "_موردی ثبت نشده_"
    parts: list[str] = []
    for table in schema.tables:
        header = f"### `{table.full_name}`"
        meta = []
        if table.primary_key:
            meta.append("کلید اصلی: " + ", ".join(f"`{c}`" for c in table.primary_key))
        if table.approximate_row_count is not None:
            meta.append(f"ردیف‌ها: ~{table.approximate_row_count}")
        if table.modify_date:
            meta.append(f"آخرین تغییر: {table.modify_date}")
        parts.append(header)
        if meta:
            parts.append("" + " · ".join(meta))
        parts.append("")
        parts.append(_columns_table(table))
        parts.append("")
    return "\n".join(parts)


def _relationships_section(rel: RelationshipMap) -> str:
    rows = rel.to_rows()
    if not rows:
        return "_هیچ کلید خارجی ثبت نشده است._"
    return md_table(
        ["جدول فرزند", "جدول والد", "کلید خارجی"],
        [(r["child"], r["parent"], r.get("name") or "—") for r in rows],
    )


def _simple_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    """columns: (کلید dict, عنوان ستون)"""
    if not rows:
        return "_موردی ثبت نشده_"
    return md_table(
        [title for _, title in columns],
        [(row.get(key) for key, _ in columns) for row in rows],
    )


def build_document(schema: DatabaseSchema, relationship: RelationshipMap | None = None) -> str:
    """ساخت محتوای database-full-documentation.md از مدل ساختار."""
    rel = relationship or _relationship_from_schema(schema)
    checked_at = schema.checked_at or datetime.now().astimezone().isoformat(timespec="seconds")
    fm = frontmatter({
        "project": PROJECT_NAME,
        "software": SOFTWARE_NAME,
        "document": "database_full_documentation",
        "database": schema.database_name,
        "database_version": _server_edition_line(schema),
        "documentation_version": DOCUMENTATION_VERSION,
        "status": "verified",
        "confidence": CONFIDENCE_VERIFIED,
        "checked_at": checked_at,
    })

    context = {
        "database_name": schema.database_name or "—",
        "server_name": schema.server_name or "—",
        "sql_version": schema.sql_version or "—",
        "edition": schema.edition or "—",
        "compatibility_level": schema.compatibility_level or "—",
        "checked_at": checked_at,
        "tables_count": len(schema.tables),
        "tables_section": _tables_section(schema),
        "relationships_section": _relationships_section(rel),
        "views_section": _simple_table(schema.views, [("ViewName", "View"), ("SchemaName", "Schema")]),
        "procedures_section": _simple_table(schema.procedures, [("name", "Procedure")]),
        "triggers_section": _simple_table(
            schema.triggers, [("name", "Trigger"), ("TableName", "جدول"), ("is_disabled", "غیرفعال")]
        ),
        "indexes_section": _simple_table(
            schema.indexes,
            [("TableName", "جدول"), ("IndexName", "شاخص"), ("IndexType", "نوع")],
        ),
        "constraints_section": _simple_table(
            schema.constraints,
            [("TableName", "جدول"), ("ConstraintName", "محدودیت"), ("ConstraintType", "نوع")],
        ),
        "confidence_note": confidence_badge(CONFIDENCE_VERIFIED),
    }

    if _TEMPLATE_PATH.exists():
        template = _TEMPLATE_PATH.read_text(encoding="utf-8")
        body = render(template, context)
        return f"{fm}\n\n{body}" if not body.startswith("---") else body

    return f"{fm}\n\n{_fallback_body(context)}"


def _relationship_from_schema(schema: DatabaseSchema) -> RelationshipMap:
    return build_relationship_map(
        [
            {
                "ForeignKeyName": fk.name,
                "SourceTable": fk.source_table,
                "TargetTable": fk.target_table,
            }
            for table in schema.tables
            for fk in table.foreign_keys
        ],
        tables=schema.table_names,
    )


def _server_edition_line(schema: DatabaseSchema) -> str:
    edition = schema.edition.split(" ")[0] if schema.edition else "SQL Server"
    return edition or "SQL Server"


def _fallback_body(ctx: dict[str, Any]) -> str:
    return f"""# مستندات کامل دیتابیس `{ctx['database_name']}`

## ۱. اطلاعات کلی

- سرور: {ctx['server_name']}
- نسخه: {ctx['sql_version']}
- Edition: {ctx['edition']}
- سطح سازگاری: {ctx['compatibility_level']}
- زمان آخرین بررسی: {ctx['checked_at']}
- تعداد جدول‌ها: {ctx['tables_count']}
- اطمینان: {ctx['confidence_note']}

## ۲. جدول‌ها و ستون‌ها

{ctx['tables_section']}

## ۳. ارتباط جداول (کلیدهای خارجی)

{ctx['relationships_section']}

## ۴. Viewها

{ctx['views_section']}

## ۵. Stored Procedureها

{ctx['procedures_section']}

## ۶. Triggerها

{ctx['triggers_section']}

## ۷. شاخص‌ها

{ctx['indexes_section']}

## ۸. محدودیت‌ها

{ctx['constraints_section']}
"""


def build_relationships_document(schema: DatabaseSchema, rel: RelationshipMap) -> str:
    """ساخت relationships.md — نقشهٔ ارتباطات."""
    fm = frontmatter({
        "project": PROJECT_NAME,
        "software": SOFTWARE_NAME,
        "document": "relationships",
        "database": schema.database_name,
        "documentation_version": DOCUMENTATION_VERSION,
        "status": "verified",
        "confidence": CONFIDENCE_VERIFIED,
    })
    orphans = sorted(rel.orphans())
    cycles = rel.cycles()
    parts = [
        fm,
        "",
        f"# نقشهٔ ارتباط جداول — `{schema.database_name}`",
        "",
        "## ارتباطات (کلید خارجی)",
        "",
        _relationships_section(rel),
        "",
        "## جدول‌های بدون ارتباط FK",
        "",
        bullet_list(orphans) if orphans else "- (همهٔ جدول‌ها به نوعی متصل‌اند)",
        "",
        "## چرخه‌ها",
        "",
        bullet_list(" ← ".join(c) for c in cycles) if cycles else "- چرخه‌ای شناسایی نشد",
        "",
        f"اطمینان: {confidence_badge(CONFIDENCE_VERIFIED)}",
        "",
    ]
    return "\n".join(parts)


def save_documents(
    schema: DatabaseSchema,
    rel: RelationshipMap | None = None,
    output_dir: Path | None = None,
) -> list[Path]:
    """ذخیرهٔ مستندات دیتابیس در output/database/ با بایگانی نسخهٔ قبلی."""
    from documentation.version_manager import archive_file, next_version_path

    directory = output_dir or OUTPUT_DATABASE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    relationship = rel or _relationship_from_schema(schema)

    saved: list[Path] = []
    main_path = directory / DATABASE_DOC_NAME
    archived = archive_file(main_path, directory / "archive")
    if archived is not None:
        # نسخهٔ بایگانی‌شده تاریخچه را حفظ می‌کند
        pass
    main_path.write_text(build_document(schema, relationship), encoding="utf-8")
    saved.append(main_path)

    rel_path = directory / RELATIONSHIPS_DOC_NAME
    rel_path.write_text(build_relationships_document(schema, relationship), encoding="utf-8")
    saved.append(rel_path)

    # نسخهٔ تاریخی ساختار (برای مقایسهٔ نسخه‌ها)
    stamp = datetime.now().strftime("%Y-%m-%d")
    versioned = next_version_path(directory / f"database-structure-{stamp}.md")
    versioned.write_text(build_document(schema, relationship), encoding="utf-8")
    saved.append(versioned)
    return saved
