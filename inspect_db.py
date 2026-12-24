#!/usr/bin/env python3
"""Holoo Live SQL Monitor — read-only database structure inspector.

Connects to SQL Server 2008+, reads the structure of the target
database (SELECT against catalog views only), and writes two fixed
Markdown documents:

    output/database/database-full-documentation.md
    output/database/relationships.md

No changes are ever made to the target database; no MDF/LDF files are
needed. Example:

    python inspect_db.py --server localhost --database Holoo \\
        --username sa --password '***' --legacy2008
"""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import datetime
from pathlib import Path

from database.connection import DEFAULT_DRIVER, build_connection_string, connect
from database.inspector import fetch_structure
from documentation.database_documenter import (
    build_database_document,
    build_relationship_document,
)

DATABASE_DOC_NAME = "database-full-documentation.md"
RELATIONSHIPS_DOC_NAME = "relationships.md"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="inspect_db.py",
        description="بازرسی فقط‌خواندنی ساختار دیتابیس SQL Server و تولید مستندات Markdown.",
        epilog=(
            "نمونه:\n"
            "  python inspect_db.py --server localhost --database Holoo "
            "--username sa --password '***' --legacy2008\n"
            "  python inspect_db.py --server localhost --instance SQLEXPRESS "
            "--database Holoo --auth windows"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--server", required=True, help="نام یا IP سرور، مثلاً localhost")
    parser.add_argument("--database", required=True, help="نام دیتابیس، مثلاً Holoo")
    parser.add_argument("--instance", help="نام instance (به‌جای پورت)")
    parser.add_argument("--port", help="پورت TCP (به‌جای instance)، مثلاً 1433")
    parser.add_argument("--auth", choices=("sql", "windows"), default="sql",
                        help="روش ورود (پیش‌فرض sql)")
    parser.add_argument("--username", help="نام کاربری SQL")
    parser.add_argument("--password", help="رمز SQL (در حالت interactive اگر وارد نشود پرسیده می‌شود)")
    parser.add_argument("--driver", default=DEFAULT_DRIVER,
                        help=f"درایور ODBC (پیش‌فرض: {DEFAULT_DRIVER})")
    parser.add_argument("--legacy2008", action="store_true",
                        help="رمزنگاری TLS خاموش می‌شود (SQL Server 2008 روی همان کامپیوتر)")
    parser.add_argument("--output-dir", default="output/database",
                        help="پوشهٔ خروجی فایل‌های MD (پیش‌فرض: output/database)")
    return parser.parse_args(argv)


def _setup_utf8() -> None:
    """Windows consoles often default to a legacy code page."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _setup_utf8()
    args = parse_args(argv)

    if args.auth == "sql":
        if not args.username:
            print("خطا: برای ورود SQL، --username را وارد کنید.", file=sys.stderr)
            return 2
        if args.password is None:
            if sys.stdin.isatty():
                args.password = getpass.getpass("رمز SQL: ")
            else:
                print("خطا: برای ورود SQL، --password را وارد کنید.", file=sys.stderr)
                return 2

    try:
        connection_string = build_connection_string(
            server=args.server,
            database=args.database,
            auth=args.auth,
            username=args.username,
            password=args.password,
            instance=args.instance,
            port=args.port,
            driver=args.driver,
            encrypt=not args.legacy2008,
        )
    except ValueError as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        return 2

    try:
        conn = connect(connection_string)
    except Exception as exc:  # noqa: BLE001 - report any driver/network error
        print(f"اتصال برقرار نشد: {exc}", file=sys.stderr)
        return 1

    try:
        structure = fetch_structure(conn)
    except Exception as exc:  # noqa: BLE001
        print(f"بازرسی ناموفق بود: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    database_doc = build_database_document(structure, server=args.server,
                                           generated_at=generated_at)
    relationships_doc = build_relationship_document(structure, server=args.server,
                                                    generated_at=generated_at)

    output_dir = Path(args.output_dir)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        database_path = output_dir / DATABASE_DOC_NAME
        relationships_path = output_dir / RELATIONSHIPS_DOC_NAME
        database_path.write_text(database_doc, encoding="utf-8")
        relationships_path.write_text(relationships_doc, encoding="utf-8")
    except OSError as exc:
        print(f"خطا در نوشتن خروجی: {exc}", file=sys.stderr)
        return 1

    counts = {key: len(structure[key]["rows"]) for key in structure}
    server_row = structure["server"]["rows"][0] if structure["server"]["rows"] else ()
    server_name = server_row[0] if server_row else args.server
    db_name = (structure["database"]["rows"][0][1]
               if structure["database"]["rows"] else args.database)

    print(f"اتصال موفق: {server_name} / {db_name}")
    print(f"  جدول‌ها: {counts.get('tables', 0)}")
    print(f"  ستون‌ها: {counts.get('columns', 0)}")
    print(f"  کلیدهای اصلی: {counts.get('primary_keys', 0)} (ستون)")
    print(f"  کلیدهای خارجی: {counts.get('foreign_keys', 0)} (ستون)")
    print(f"  ایندکس‌ها: {counts.get('indexes', 0)} | "
          f"View: {counts.get('views', 0)} | "
          f"Procedure: {counts.get('procedures', 0)} | "
          f"Function: {counts.get('functions', 0)} | "
          f"Trigger: {counts.get('triggers', 0)}")
    print("فایل‌های تولیدشده:")
    print(f"  {database_path.resolve()}")
    print(f"  {relationships_path.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
