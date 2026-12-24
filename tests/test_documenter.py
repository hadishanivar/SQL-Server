import unittest
from datetime import datetime

from documentation.database_documenter import (
    build_database_document,
    build_relationship_document,
)
from documentation.markdown_generator import cell, front_matter, render_table


def make_structure():
    """A small but complete fake structure covering every section."""
    return {
        "server": {
            "headers": ["ServerName", "SQLVersion", "Edition", "ProductVersion",
                        "ProductLevel", "CurrentDatabase"],
            "rows": [("SQL01", "Microsoft SQL Server 2008 (SP4)\nsecond line",
                      "Standard Edition", "10.0.6002", "SP4", "Holoo")],
        },
        "database": {
            "headers": ["DatabaseId", "DatabaseName", "State", "RecoveryModel",
                        "CompatibilityLevel", "Collation"],
            "rows": [(7, "Holoo", "ONLINE", "FULL", 100, "Persian_CI_AS")],
        },
        "tables": {
            "headers": ["SchemaName", "TableName", "RowCountApprox",
                        "CreatedOn", "ModifiedOn"],
            "rows": [
                ("dbo", "Invoice", 1250,
                 datetime(2026, 1, 1, 10, 0, 0), datetime(2026, 12, 24, 9, 30, 0)),
                ("dbo", "weird|name", 0, datetime(2026, 1, 1), datetime(2026, 1, 2)),
                ("dbo", "Log", 999999, datetime(2026, 1, 1), datetime(2026, 1, 2)),
            ],
        },
        "columns": {
            "headers": ["SchemaName", "TableName", "ColumnId", "ColumnName",
                        "DataType", "MaxLength", "Precision", "Scale",
                        "IsNullable", "IsIdentity", "IsComputed", "IsPrimaryKey"],
            "rows": [
                ("dbo", "Invoice", 1, "Id", "int", 4, 10, 0, False, True, False, True),
                ("dbo", "Invoice", 2, "Title", "nvarchar", 200, 0, 0, True, False, False, False),
                ("dbo", "Invoice", 3, "Payload", "varchar", -1, 0, 0, True, False, False, False),
                ("dbo", "Invoice", 4, "Total", "decimal", 9, 18, 2, False, False, False, False),
            ],
        },
        "primary_keys": {
            "headers": ["SchemaName", "TableName", "KeyOrdinal", "ColumnName", "IndexName"],
            "rows": [("dbo", "Invoice", 1, "Id", "PK_Invoice")],
        },
        "foreign_keys": {
            "headers": ["ForeignKeyName", "SourceSchema", "SourceTable",
                        "SourceColumn", "TargetSchema", "TargetTable",
                        "TargetColumn", "ColumnOrdinal", "OnDelete", "OnUpdate"],
            "rows": [
                ("FK_Invoice_Customer", "dbo", "Invoice", "CustomerId",
                 "dbo", "Customer", "Id", 1, 1, 0),
                ("FK_InvoiceLine_Invoice", "dbo", "InvoiceLine", "InvoiceId",
                 "dbo", "Invoice", "Id", 1, 1, 0),
            ],
        },
        "indexes": {
            "headers": ["SchemaName", "TableName", "IndexName", "IndexType",
                        "IsUnique", "KeyOrdinal", "IsIncluded", "IsDescending",
                        "ColumnName"],
            "rows": [
                ("dbo", "Invoice", "IX_Invoice_Customer", "NONCLUSTERED",
                 False, 1, False, False, "CustomerId"),
            ],
        },
        "check_constraints": {
            "headers": ["SchemaName", "TableName", "ConstraintName",
                        "Definition", "IsDisabled"],
            "rows": [("dbo", "Invoice", "CK_Invoice_Total",
                      "([Total] >= 0)", False)],
        },
        "unique_constraints": {
            "headers": ["SchemaName", "TableName", "ConstraintName",
                        "KeyOrdinal", "ColumnName"],
            "rows": [("dbo", "Customer", "UQ_Customer_Code", 1, "Code")],
        },
        "default_constraints": {
            "headers": ["SchemaName", "TableName", "ColumnName",
                        "ConstraintName", "Definition"],
            "rows": [("dbo", "Invoice", "Qty", "DF_Invoice_Qty", "((1))")],
        },
        "views": {
            "headers": ["SchemaName", "ViewName", "CreatedOn", "ModifiedOn",
                        "Definition"],
            "rows": [("dbo", "v_OpenInvoices", datetime(2026, 1, 1),
                      datetime(2026, 1, 2),
                      "CREATE VIEW dbo.v_OpenInvoices\nAS\nSELECT 1 -- x|y")],
        },
        "procedures": {"headers": ["SchemaName", "ProcedureName", "CreatedOn",
                                   "ModifiedOn", "Definition"], "rows": []},
        "functions": {"headers": ["SchemaName", "FunctionName", "FunctionType",
                                  "CreatedOn", "ModifiedOn", "Definition"],
                      "rows": []},
        "triggers": {
            "headers": ["TriggerName", "SchemaName", "TableName", "IsDisabled",
                        "CreatedOn", "ModifiedOn", "Definition"],
            "rows": [("tr_Invoice_Audit", "dbo", "Invoice", False,
                      datetime(2026, 1, 1), datetime(2026, 1, 1),
                      "CREATE TRIGGER tr_Invoice_Audit ON dbo.Invoice AFTER INSERT AS BEGIN END")],
        },
    }


class MarkdownHelperTests(unittest.TestCase):
    def test_cell_formats_types(self):
        self.assertEqual(cell(None), "—")
        self.assertEqual(cell(True), "Yes")
        self.assertEqual(cell(False), "No")
        self.assertEqual(cell(1250, "RowCountApprox"), "1,250")
        self.assertEqual(cell("a\nb"), "a b")
        self.assertEqual(cell(b"\x01\x02"), "<binary 2 bytes>")

    def test_front_matter_quotes_strings(self):
        text = front_matter({"database": "Holoo", "n": 3, "flag": True})
        self.assertEqual(text.splitlines()[0], "---")
        self.assertIn('database: "Holoo"', text)
        self.assertIn("n: 3", text)
        self.assertIn("flag: true", text)

    def test_render_table_escapes_pipes(self):
        text = render_table(["A"], [("x|y",)])
        self.assertIn("x\\|y", text)


class DatabaseDocumentTests(unittest.TestCase):
    def setUp(self):
        self.structure = make_structure()
        self.doc = build_database_document(
            self.structure, server="SQL01", generated_at="2026-12-24T10:00:00+00:00")

    def test_front_matter_and_title(self):
        self.assertIn('document_type: "database-full"', self.doc)
        self.assertIn('database: "Holoo"', self.doc)
        self.assertIn("inspection_mode: \"read-only\"", self.doc)
        self.assertIn("# Database Full Documentation — Holoo", self.doc)
        self.assertIn("2026-12-24T10:00:00+00:00", self.doc)

    def test_all_sections_present(self):
        for heading in ("## 1. Server & Database Information", "## 2. Tables",
                        "## 3. Columns", "## 4. Primary Keys", "## 5. Foreign Keys",
                        "## 6. Indexes", "## 7. Constraints",
                        "## 8. Programmability", "## 9. Documentation Metadata"):
            self.assertIn(heading, self.doc)

    def test_pipes_in_values_are_escaped(self):
        self.assertIn("weird\\|name", self.doc)

    def test_length_shows_chars_and_max(self):
        # nvarchar(100) -> stored as 200 bytes -> shown as 100 characters
        self.assertIn("| dbo.Invoice | 2 | Title | nvarchar | 100 |", self.doc)
        self.assertIn("| dbo.Invoice | 3 | Payload | varchar | MAX |", self.doc)

    def test_booleans_rendered_yes_no(self):
        self.assertIn("| dbo.Invoice | 1 | Id | int | 4 | 10 | 0 | No | Yes | No | Yes |",
                      self.doc)

    def test_empty_section_gets_note(self):
        self.assertIn("_No stored procedures found in this database._", self.doc)

    def test_view_definition_in_details_block(self):
        self.assertIn("<details>", self.doc)
        self.assertIn("CREATE VIEW dbo.v_OpenInvoices", self.doc)
        self.assertIn("<summary>dbo.v_OpenInvoices</summary>", self.doc)

    def test_trigger_definition_present(self):
        self.assertIn("CREATE TRIGGER tr_Invoice_Audit", self.doc)

    def test_metadata_counts(self):
        self.assertIn("| tables | 3 |", self.doc)
        self.assertIn("| columns | 4 |", self.doc)

    def test_row_counts_are_grouped(self):
        self.assertIn("| 1 | dbo | Invoice | 1,250 |", self.doc)
        self.assertIn("| 3 | dbo | Log | 999,999 |", self.doc)


class RelationshipDocumentTests(unittest.TestCase):
    def setUp(self):
        self.structure = make_structure()
        self.doc = build_relationship_document(
            self.structure, server="SQL01", generated_at="2026-12-24T10:00:00+00:00")

    def test_front_matter(self):
        self.assertIn('document_type: "relationships"', self.doc)
        self.assertIn("# Table Relationships — Holoo", self.doc)

    def test_fk_map_with_action_names(self):
        self.assertIn("| 1 | FK_Invoice_Customer | dbo.Invoice | CustomerId | "
                      "dbo.Customer | Id | CASCADE | NO ACTION |", self.doc)
        self.assertIn("| 2 | FK_InvoiceLine_Invoice | dbo.InvoiceLine | InvoiceId | "
                      "dbo.Invoice | Id | CASCADE | NO ACTION |", self.doc)

    def test_per_table_sections(self):
        self.assertIn("### dbo.Invoice", self.doc)
        self.assertIn("**References:**", self.doc)
        self.assertIn("**Referenced by:**", self.doc)
        # Log table has no relations at all
        self.assertIn("_References: none._", self.doc)
        self.assertIn("_Referenced by: none._", self.doc)

    def test_tables_without_primary_key_listed(self):
        # Invoice has a PK; weird|name and Log do not
        self.assertIn("## 3. Tables without Primary Key", self.doc)
        self.assertIn("| dbo.weird\\|name |", self.doc)
        self.assertIn("| dbo.Log |", self.doc)
        section = self.doc.split("## 3. Tables without Primary Key")[1].split("## 4.")[0]
        self.assertNotIn("| dbo.Invoice |", section)

    def test_summary_counts(self):
        self.assertIn("| tables | 3 |", self.doc)
        self.assertIn("| FK constraints | 2 |", self.doc)
        self.assertIn("| tables without primary key | 2 |", self.doc)


if __name__ == "__main__":
    unittest.main()
