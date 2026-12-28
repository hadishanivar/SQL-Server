"""تست‌های واحد اسکلت Holoo Live SQL Monitor (بدون دیتابیس و بدون GUI)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

# ریشهٔ پروژه روی sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import event_manager as ev  # noqa: E402
from database.relationship_reader import build_relationship_map  # noqa: E402
from database.schema_reader import build_schema  # noqa: E402
from database.sql2008_compatibility import (  # noqa: E402
    paginate_sql,
    recommended_strategy,
    supports_cdc,
)
from documentation.markdown_generator import (  # noqa: E402
    frontmatter,
    md_table,
    render,
    slugify,
)
from documentation.operation_documenter import build_document, mask_value  # noqa: E402
from documentation.version_manager import (  # noqa: E402
    next_operation_path,
    next_version_path,
    operation_filename,
    parse_operation_filename,
)
from monitoring.audit_manager import install  # noqa: E402
from monitoring.event_reader import (  # noqa: E402
    ChangeEvent,
    ColumnChange,
    OP_ADD_COLUMN,
    OP_INSERT,
    OP_UPDATE,
    latest_column_changes,
)
from monitoring.transaction_tracker import group_by_transaction  # noqa: E402
from recorder.correlation_engine import (  # noqa: E402
    CorrelationContext,
    partition_events,
    score_event,
)
from recorder.operation_analyzer import analyze  # noqa: E402
from recorder.operation_capture import OperationRecorder  # noqa: E402
from recorder.session_manager import SessionStore  # noqa: E402

SAMPLE_REPORT = {
    "checked_at": "2026-12-24T10:00:00+00:00",
    "server_info": [{
        "ServerName": "SRV", "SQLVersion": "10.0.6000.29",
        "Edition": "Enterprise Edition", "ProductVersion": "10.0.6000.29",
        "CurrentDatabase": "Holoo",
    }],
    "database_info": [{
        "name": "Holoo", "state_desc": "ONLINE",
        "recovery_model_desc": "FULL", "compatibility_level": 100,
    }],
    "tables": [
        {"SchemaName": "dbo", "TableName": "Invoice",
         "create_date": "2026-01-01", "modify_date": "2026-12-01"},
        {"SchemaName": "dbo", "TableName": "InvoiceDetail",
         "create_date": "2026-01-01", "modify_date": "2026-12-01"},
        {"SchemaName": "dbo", "TableName": "Orphan",
         "create_date": "2026-01-01", "modify_date": "2026-12-01"},
    ],
    "columns": [
        {"TableName": "Invoice", "ColumnName": "ID", "DataType": "int",
         "max_length": 4, "precision": 10, "scale": 0,
         "is_nullable": False, "is_identity": True},
        {"TableName": "Invoice", "ColumnName": "CustomerPhone", "DataType": "nvarchar",
         "max_length": 24, "precision": 0, "scale": 0,
         "is_nullable": True, "is_identity": False},
        {"TableName": "InvoiceDetail", "ColumnName": "ID", "DataType": "int",
         "max_length": 4, "precision": 10, "scale": 0,
         "is_nullable": False, "is_identity": True},
        {"TableName": "InvoiceDetail", "ColumnName": "InvoiceID", "DataType": "int",
         "max_length": 4, "precision": 10, "scale": 0,
         "is_nullable": False, "is_identity": False},
        {"TableName": "Orphan", "ColumnName": "X", "DataType": "int",
         "max_length": 4, "precision": 10, "scale": 0,
         "is_nullable": True, "is_identity": False},
    ],
    "primary_keys": [
        {"TableName": "Invoice", "PrimaryKeyColumn": "ID", "IndexName": "PK_Invoice"},
        {"TableName": "InvoiceDetail", "PrimaryKeyColumn": "ID", "IndexName": "PK_Detail"},
    ],
    "foreign_keys": [{
        "ForeignKeyName": "FK_Detail_Invoice",
        "SourceTable": "InvoiceDetail", "SourceColumn": "InvoiceID",
        "TargetTable": "Invoice", "TargetColumn": "ID",
    }],
    "triggers": [], "procedures": [], "views": [],
    "indexes": [], "constraints": [], "defaults": [],
    "row_counts": [{"SchemaName": "dbo", "TableName": "Invoice", "ApproxRowCount": 12}],
}


def make_event(table: str, operation: str = OP_INSERT, minute: int = 0,
               spid: int = 42, key_id: int = 1) -> ChangeEvent:
    return ChangeEvent(
        table=table,
        operation=operation,
        detected_at=f"2026-12-24T10:{minute:02d}:00+00:00",
        spid=spid,
        pk_values={"ID": key_id},
        changes=[ColumnChange(column="Amount", old=None if operation == OP_INSERT else 1,
                              new=25000000)],
        source="trigger",
    )


class MarkdownTests(unittest.TestCase):
    def test_frontmatter_and_table(self):
        fm = frontmatter({"project": "P", "status": "draft", "count": 3})
        self.assertTrue(fm.startswith("---\n"))
        self.assertIn("project: P", fm)
        self.assertIn("count: 3", fm)
        table = md_table(["a", "b"], [["x|y", "line1\nline2"]])
        self.assertIn("x\\|y", table)
        self.assertIn("line1 line2", table)

    def test_render_and_slug(self):
        self.assertEqual(render("hi ${name}", {"name": "abc"}), "hi abc")
        self.assertEqual(render("hi ${missing}", {}), "hi ${missing}")
        self.assertEqual(slugify("ثبت فاکتور فروش"), "ثبت_فاکتور_فروش")
        self.assertEqual(slugify("Invoice Create"), "invoice_create")


class VersionManagerTests(unittest.TestCase):
    def test_next_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            self.assertEqual(next_version_path(path), path)
            path.write_text("v1", encoding="utf-8")
            v2 = next_version_path(path)
            self.assertEqual(v2.name, "doc-v2.md")
            v2.write_text("v2", encoding="utf-8")
            self.assertEqual(next_version_path(path).name, "doc-v3.md")

    def test_operation_filename(self):
        name = operation_filename("invoice_create")
        parsed = parse_operation_filename(name)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["slug"], "invoice_create")
        self.assertEqual(parsed["version"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            first = next_operation_path(Path(tmp), "invoice_create")
            first.write_text("x", encoding="utf-8")
            second = next_operation_path(Path(tmp), "invoice_create")
            self.assertEqual(second.name, first.stem + "-v2.md")


class SchemaAndRelationshipTests(unittest.TestCase):
    def test_build_schema(self):
        schema = build_schema(SAMPLE_REPORT)
        self.assertEqual(schema.database_name, "Holoo")
        self.assertEqual(len(schema.tables), 3)
        invoice = schema.table("Invoice")
        self.assertEqual(invoice.primary_key, ["ID"])
        self.assertEqual(invoice.approximate_row_count, 12)
        phone = invoice.column("CustomerPhone")
        self.assertEqual(phone.type_display, "nvarchar(12)")

    def test_relationship_map(self):
        schema = build_schema(SAMPLE_REPORT)
        rel = build_relationship_map(
            [{"SourceTable": f.source_table, "TargetTable": f.target_table}
             for t in schema.tables for f in t.foreign_keys],
            tables=schema.table_names,
        )
        self.assertEqual(rel.distance("InvoiceDetail", "Invoice"), 1)
        self.assertEqual(rel.distance("Invoice", "InvoiceDetail"), 1)
        self.assertIn("Orphan", rel.orphans())
        self.assertEqual(rel.cycles(), [])


class Sql2008Tests(unittest.TestCase):
    def test_cdc_detection(self):
        self.assertTrue(supports_cdc("Enterprise Edition", "10.0.6000.29"))
        self.assertFalse(supports_cdc("Standard Edition", "10.0.6000.29"))
        self.assertEqual(recommended_strategy("Standard Edition", "10.0"), "trigger")

    def test_pagination(self):
        sql = paginate_sql("SELECT ID, Name FROM dbo.T", "ID", 3, 50)
        self.assertIn("ROW_NUMBER()", sql)
        self.assertNotIn("OFFSET", sql)
        self.assertIn("> 100", sql)      # (3-1)*50
        self.assertIn("<= 150", sql)
        with self.assertRaises(ValueError):
            paginate_sql("DELETE FROM t", "ID", 1, 10)


class AuditGuardTests(unittest.TestCase):
    def test_install_requires_confirmation(self):
        tables = [{"name": "Invoice", "primary_key": ["ID"]}]
        with self.assertRaises(PermissionError):
            install(tables)
        with self.assertRaises(PermissionError):
            install(tables, allow_install=True, target_is_copy=False)
        script = install(tables, allow_install=True, target_is_copy=True)
        self.assertIn("CREATE TRIGGER", script)
        self.assertIn("capture_events", script)

    def test_trigger_needs_primary_key(self):
        from monitoring.audit_manager import build_capture_trigger_sql
        with self.assertRaises(ValueError):
            build_capture_trigger_sql("NoKey", [])


class EventAndTrackerTests(unittest.TestCase):
    def test_event_roundtrip(self):
        event = make_event("Invoice")
        restored = ChangeEvent.from_json(event.to_json())
        self.assertEqual(restored.table, "Invoice")
        self.assertEqual(restored.operation, OP_INSERT)
        with self.assertRaises(ValueError):
            ChangeEvent(table="T", operation="UPSERT")

    def test_latest_column_changes_keep_only_newest_value_per_cell(self):
        first = ChangeEvent(
            table="Invoice", operation=OP_UPDATE, detected_at="2026-12-24T10:00:00+00:00",
            pk_values={"ID": 1},
            changes=[ColumnChange(column="Amount", old=1, new=2),
                     ColumnChange(column="Title", old="a", new="b")],
        )
        second = ChangeEvent(
            table="Invoice", operation=OP_UPDATE, detected_at="2026-12-24T10:01:00+00:00",
            pk_values={"ID": 1}, changes=[ColumnChange(column="Amount", old=2, new=3)],
        )
        other_record = ChangeEvent(
            table="Invoice", operation=OP_UPDATE, detected_at="2026-12-24T10:02:00+00:00",
            pk_values={"ID": 2}, changes=[ColumnChange(column="Amount", old=8, new=9)],
        )
        rows = latest_column_changes([first, second, other_record])
        self.assertEqual(len(rows), 3)
        amount_for_1 = [change for event, change in rows
                        if event.pk_values == {"ID": 1} and change.column == "Amount"]
        self.assertEqual(len(amount_for_1), 1)
        self.assertEqual((amount_for_1[0].old, amount_for_1[0].new), (2, 3))
        self.assertEqual(len(first.changes), 2)  # source events are not mutated

    def test_grouping(self):
        events = [
            make_event("Invoice", minute=0),
            make_event("InvoiceDetail", minute=0),
            make_event("Other", minute=5, spid=7),
        ]
        groups = group_by_transaction(events, max_gap_seconds=5.0)
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0].spid, 42)
        self.assertEqual(len(groups[0].events), 2)


class CorrelationTests(unittest.TestCase):
    def test_core_table_scores_high(self):
        context = CorrelationContext.from_times(
            "2026-12-24T10:00:00+00:00", "2026-12-24T11:00:00+00:00",
            core_tables={"Invoice"},
        )
        context.dominant_spid = 42
        related_event = make_event("Invoice", minute=1)
        far_event = make_event("UnrelatedThing", minute=1, spid=999)
        self.assertGreaterEqual(score_event(related_event, context), 0.9)
        self.assertLess(score_event(far_event, context), 0.5)

    def test_partition_marks_suspicious(self):
        context = CorrelationContext.from_times(
            "2026-12-24T10:00:00+00:00", "2026-12-24T11:00:00+00:00",
            core_tables={"Invoice"},
        )
        context.dominant_spid = 42
        events = [make_event("Invoice", minute=1), make_event("Noise", minute=2, spid=999)]
        related, suspicious, scores = partition_events(events, context)
        self.assertEqual([e.table for e in related], ["Invoice"])
        self.assertEqual([e.table for e in suspicious], ["Noise"])
        self.assertEqual(len(scores), 2)


class AnalyzerTests(unittest.TestCase):
    def test_analysis_confidence_and_questions(self):
        related = [make_event("Invoice", minute=0), make_event("InvoiceDetail", minute=1)]
        suspicious = [make_event("Noise", minute=2, spid=999)]
        analysis = analyze("ثبت فاکتور فروش", related, suspicious)
        self.assertEqual(analysis.confidence, "inferred")
        self.assertEqual(analysis.changed_table_names, ["Invoice", "InvoiceDetail"])
        self.assertEqual(analysis.suspicious_table_names, ["Noise"])
        self.assertTrue(analysis.questions)
        self.assertTrue(analysis.sequence)
        self.assertEqual(analysis.sequence[0]["step"], 1)

    def test_empty_analysis_is_pending(self):
        analysis = analyze("کاری نشد", [], [])
        self.assertEqual(analysis.confidence, "pending")


class RecorderTests(unittest.TestCase):
    def test_full_recording_cycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "s.db")
            bus = ev.EventManager()
            recorder = OperationRecorder(store, bus)

            progress = []
            bus.subscribe(ev.EVENT_RECORDING_PROGRESS, lambda m: progress.append(m))

            with self.assertRaises(RuntimeError):
                recorder.stop()          # بدون شروع
            session_id = recorder.start("ثبت فاکتور فروش")
            self.assertTrue(recorder.is_recording)
            recorder.ingest(make_event("Invoice", minute=0))
            recorder.ingest(make_event("Noise", minute=1, spid=999), suspicious=True)

            self.assertEqual(recorder.counters()["events"], 2)
            self.assertEqual(recorder.counters()["suspicious"], 1)
            self.assertTrue(progress)

            summary = recorder.stop()
            self.assertEqual(summary.event_count, 2)
            self.assertEqual(summary.suspicious_count, 1)
            self.assertFalse(recorder.is_recording)

            stored = store.get_session(session_id)
            self.assertEqual(stored["status"], "stopped")
            self.assertEqual(len(store.events(session_id)), 2)
            # پس از توقف، شروع نشست جدید مجاز است
            second_id = recorder.start("فاکتور دوم")
            self.assertNotEqual(second_id, session_id)
            store.close()

    def test_operation_requires_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "s.db")
            recorder = OperationRecorder(store, ev.EventManager())
            with self.assertRaises(ValueError):
                recorder.start("   ")
            store.close()

    def test_schema_event_is_recorded_and_analyzed(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SessionStore(Path(tmp) / "s.db")
            bus = ev.EventManager()
            recorder = OperationRecorder(store, bus)
            recorder.start("تغییر ساختار")
            event = ChangeEvent(
                table="Invoice", operation=OP_ADD_COLUMN,
                changes=[ColumnChange(column="Title", new={"data_type": "nvarchar"})],
            )
            bus.publish(ev.EVENT_SCHEMA_CHANGE_DETECTED, event.to_dict())
            summary = recorder.stop()
            self.assertEqual(summary.event_count, 1)
            analysis = analyze("تغییر ساختار", recorder.captured_events)
            self.assertEqual(analysis.tables[0].operation, OP_ADD_COLUMN)
            store.close()


class MaskingTests(unittest.TestCase):
    def test_mask_value(self):
        self.assertEqual(mask_value("09121234567")[:4], "09**")
        self.assertEqual(mask_value("ab"), "***")

    def test_sensitive_document_masked(self):
        from monitoring.event_reader import ChangeEvent as CE

        sensitive = CE(
            table="Customer", operation=OP_UPDATE,
            detected_at="2026-12-24T10:00:00+00:00", spid=1,
            pk_values={"ID": 1},
            changes=[ColumnChange(column="Phone", old="09121234567", new="09351112233")],
        )
        analysis = analyze("ویرایش مشتری", [sensitive], [])
        doc = build_document({"operation": "ویرایش مشتری", "id": 1}, analysis, mask=True)
        self.assertNotIn("09121234567", doc)
        self.assertNotIn("09351112233", doc)


class DocumentTests(unittest.TestCase):
    def test_operation_values_keep_only_latest_field_value(self):
        from documentation.operation_documenter import build_document

        first = ChangeEvent(
            table="Invoice", operation=OP_UPDATE, detected_at="2026-12-24T10:00:00+00:00",
            pk_values={"ID": 1},
            changes=[ColumnChange(column="Amount", old="old-amount", new="middle-amount"),
                     ColumnChange(column="Title", old="old-title", new="new-title")],
        )
        second = ChangeEvent(
            table="Invoice", operation=OP_UPDATE, detected_at="2026-12-24T10:01:00+00:00",
            pk_values={"ID": 1}, changes=[ColumnChange(column="Amount", old="middle-amount", new="latest-amount")],
        )
        analysis = analyze("ویرایش فاکتور", [first, second], [])
        document = build_document({"operation": "ویرایش فاکتور", "id": 1}, analysis)
        self.assertIn("latest-amount", document)
        self.assertNotIn("old-amount", document)
        # The intermediate value is the old side of the latest transition,
        # but it must not appear as a separate historical row.
        self.assertEqual(document.count("middle-amount"), 1)
        self.assertIn("old-title", document)

    def test_database_document_from_sample(self):
        from documentation.database_documenter import build_document
        from database.relationship_reader import build_relationship_map as brm

        schema = build_schema(SAMPLE_REPORT)
        rel = brm(
            [{"ForeignKeyName": f.name,
              "SourceTable": f.source_table, "TargetTable": f.target_table}
             for t in schema.tables for f in t.foreign_keys],
            tables=schema.table_names,
        )
        doc = build_document(schema, rel)
        self.assertIn("Holoo", doc)
        self.assertIn("InvoiceDetail", doc)
        self.assertIn("FK_Detail_Invoice", doc)
        self.assertIn("checked_at", doc)
        self.assertIn("verified", doc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
