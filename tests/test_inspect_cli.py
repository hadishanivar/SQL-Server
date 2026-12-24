import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import inspect_db
from database.inspector import READ_ONLY_QUERIES
from test_documenter import make_structure
from test_inspector import FakeConnection, FakeCursor


def fake_connection():
    structure = make_structure()
    cursors = [FakeCursor(headers=structure[key]["headers"], rows=structure[key]["rows"])
               for key, _ in READ_ONLY_QUERIES]
    return FakeConnection(cursors)


class InspectCliTests(unittest.TestCase):
    def test_main_writes_both_documents(self):
        conn = fake_connection()
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = str(Path(tmp) / "nested" / "out")
            with patch.object(inspect_db, "connect", return_value=conn):
                with redirect_stdout(io.StringIO()) as stdout:
                    code = inspect_db.main([
                        "--server", "localhost", "--database", "Holoo",
                        "--username", "sa", "--password", "secret",
                        "--legacy2008", "--output-dir", output_dir,
                    ])
            self.assertEqual(code, 0)
            self.assertTrue(conn.closed)
            database_path = Path(output_dir) / "database-full-documentation.md"
            relationships_path = Path(output_dir) / "relationships.md"
            self.assertTrue(database_path.is_file())
            self.assertTrue(relationships_path.is_file())
            database_text = database_path.read_text(encoding="utf-8")
            relationships_text = relationships_path.read_text(encoding="utf-8")
            self.assertIn('document_type: "database-full"', database_text)
            self.assertIn("# Database Full Documentation — Holoo", database_text)
            self.assertIn('document_type: "relationships"', relationships_text)
            output = stdout.getvalue()
            self.assertIn("اتصال موفق", output)
            self.assertIn(str(database_path.resolve()), output)
            # the password must never leak into output or documents
            self.assertNotIn("secret", output)
            self.assertNotIn("secret", database_text)

    def test_main_requires_username_for_sql_auth(self):
        with redirect_stdout(io.StringIO()):
            with patch.object(inspect_db, "sys") as fake_sys:
                fake_sys.stdin.isatty.return_value = False
                code = inspect_db.main(["--server", "localhost", "--database", "Holoo"])
        self.assertEqual(code, 2)

    def test_main_reports_connection_failure(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with patch.object(inspect_db, "connect",
                              side_effect=RuntimeError("driver unavailable")):
                code = inspect_db.main([
                    "--server", "localhost", "--database", "Holoo",
                    "--username", "sa", "--password", "x",
                ])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
