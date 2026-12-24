"""Holoo Live SQL Monitor — نقطهٔ ورود برنامه.

اجرا:
    python main.py              # رابط گرافیکی دسکتاپ
    python main.py --selftest   # آزمون خودکار بدون نیاز به دیتابیس/GUI

اصل اول: اتصال به دیتابیس هلو همیشه فقط‌خواندنی است.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

# اجازهٔ اجرای مستقیم از ریشهٔ پروژه
sys.path.insert(0, str(Path(__file__).resolve().parent))


def selftest() -> int:
    """آزمون سلامت ماژول‌ها بدون دیتابیس و بدون GUI."""
    failures: list[str] = []

    def check(name: str, fn) -> None:
        try:
            fn()
            print(f"  [ok] {name}")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{name}: {exc}")
            print(f"  [FAIL] {name}: {exc}")

    print("Holoo Live SQL Monitor — selftest")

    # ۱) وارد کردن همهٔ ماژول‌ها (بدون tkinter در حالت headless)
    def import_all() -> None:
        import core.config  # noqa: F401
        import core.event_manager  # noqa: F401
        import core.scheduler  # noqa: F401
        import core.monitor_engine  # noqa: F401
        import database.connection  # noqa: F401
        import database.inspector  # noqa: F401
        import database.schema_reader  # noqa: F401
        import database.relationship_reader  # noqa: F401
        import database.sql2008_compatibility  # noqa: F401
        import monitoring.change_detector  # noqa: F401
        import monitoring.audit_manager  # noqa: F401
        import monitoring.event_reader  # noqa: F401
        import monitoring.transaction_tracker  # noqa: F401
        import recorder.session_manager  # noqa: F401
        import recorder.operation_capture  # noqa: F401
        import recorder.correlation_engine  # noqa: F401
        import recorder.operation_analyzer  # noqa: F401
        import documentation.markdown_generator  # noqa: F401
        import documentation.version_manager  # noqa: F401
        import documentation.database_documenter  # noqa: F401
        import documentation.operation_documenter  # noqa: F401

    check("import همهٔ ماژول‌ها", import_all)

    # ۲) ساخت نمونهٔ سند دیتابیس از دادهٔ ساختگی (بدون اتصال)
    def database_doc() -> None:
        from database.schema_reader import build_schema
        from documentation.database_documenter import build_document

        report = {
            "checked_at": "2026-12-24T10:00:00+00:00",
            "server_info": [{"ServerName": "TEST", "SQLVersion": "10.0.6000.29",
                             "Edition": "Enterprise Edition", "ProductVersion": "10.0.6000.29",
                             "CurrentDatabase": "HolooTest"}],
            "database_info": [{"name": "HolooTest", "state_desc": "ONLINE",
                               "recovery_model_desc": "FULL", "compatibility_level": 100}],
            "tables": [{"SchemaName": "dbo", "TableName": "Invoice",
                        "create_date": "2026-01-01", "modify_date": "2026-12-01"}],
            "columns": [
                {"TableName": "Invoice", "ColumnName": "ID", "DataType": "int",
                 "max_length": 4, "precision": 10, "scale": 0,
                 "is_nullable": False, "is_identity": True},
                {"TableName": "Invoice", "ColumnName": "Amount", "DataType": "decimal",
                 "max_length": 9, "precision": 18, "scale": 3,
                 "is_nullable": True, "is_identity": False},
            ],
            "primary_keys": [{"TableName": "Invoice", "PrimaryKeyColumn": "ID",
                              "IndexName": "PK_Invoice"}],
            "foreign_keys": [], "triggers": [], "procedures": [], "views": [],
            "indexes": [], "constraints": [], "defaults": [], "row_counts": [],
        }
        schema = build_schema(report)
        assert schema.table_names == ["Invoice"], schema.table_names
        doc = build_document(schema)
        assert "HolooTest" in doc and "Invoice" in doc and "---" in doc

    check("ساخت database-full-documentation.md از دادهٔ نمونه", database_doc)

    # ۳) چرخهٔ ضبط عملیات + تحلیل + سند عملیات
    def operation_doc() -> None:
        from core import event_manager as ev
        from documentation.operation_documenter import build_document
        from monitoring.event_reader import ChangeEvent, ColumnChange, OP_INSERT
        from recorder.correlation_engine import CorrelationContext, partition_events
        from recorder.operation_capture import OperationRecorder
        from recorder.operation_analyzer import analyze
        from recorder.session_manager import SessionStore

        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "test.db")
            bus = ev.EventManager()
            recorder = OperationRecorder(store, bus)
            recorder.start("ثبت فاکتور فروش", "فاکتور فروش آزمایشی")

            base = "2026-12-24T10:0"
            for i, (table, op) in enumerate([
                ("Invoice", OP_INSERT), ("InvoiceDetail", OP_INSERT), ("Stock", "UPDATE"),
            ]):
                event = ChangeEvent(
                    table=table,
                    operation=op,
                    detected_at=f"{base}{i}:00+00:00",
                    spid=42,
                    pk_values={"ID": 100 + i},
                    changes=[ColumnChange(column="Amount", old=None, new=25000000)],
                    source="trigger",
                )
                recorder.ingest(event)

            summary = recorder.stop("تست")
            assert summary.event_count == 3, summary.event_count

            context = CorrelationContext.from_times(
                summary.started_at, summary.ended_at, core_tables={"Invoice"}
            )
            related, suspicious, scores = partition_events(recorder.captured_events, context)
            analysis = analyze(summary.operation, related, suspicious, scores)
            doc = build_document(
                store.get_session(summary.session_id) or {}, analysis, mask=True
            )
            assert "Invoice" in doc and "Confidence" in doc
            assert "operation" in doc.lower()
            store.close()

    check("چرخهٔ ضبط → تحلیل → سند عملیات", operation_doc)

    # ۴) سازگاری 2008 و نام‌گذاری نسخه‌ها
    def compat_and_versions() -> None:
        from database.sql2008_compatibility import (
            paginate_sql,
            recommended_strategy,
            supports_cdc,
        )
        from documentation.version_manager import next_version_path

        assert supports_cdc("Enterprise Edition", "10.0.6000.29") is True
        assert supports_cdc("Standard Edition", "10.0.6000.29") is False
        assert recommended_strategy("Standard Edition", "10.0") == "trigger"
        sql = paginate_sql("SELECT ID, Name FROM dbo.Invoice", "ID", 2, 25)
        assert "ROW_NUMBER()" in sql and "OFFSET" not in sql

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            assert next_version_path(path) == path
            path.write_text("x", encoding="utf-8")
            assert next_version_path(path).name == "doc-v2.md"

    check("سازگاری SQL 2008 + نسخه‌بندی مستندات", compat_and_versions)

    # ۵) نگهبان نصب Trigger (اصل اول پروژه)
    def install_guard() -> None:
        from monitoring.audit_manager import install

        try:
            install([{"name": "Invoice", "primary_key": ["ID"]}])
        except PermissionError:
            return
        raise AssertionError("بدون تأیید صریح، اسکریپت نصب صادر نشد!")

    check("نگهبان نصب Trigger (read-only)", install_guard)

    print()
    if failures:
        print(f"نتیجه: {len(failures)} مورد ناموفق")
        return 1
    print("نتیجه: همهٔ بررسی‌ها موفق بود ✓")
    return 0


def run_gui() -> int:
    from interface.dashboard import run

    run()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Holoo Live SQL Monitor")
    parser.add_argument("--selftest", action="store_true",
                        help="اجرای آزمون سلامت بدون GUI و بدون دیتابیس")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
