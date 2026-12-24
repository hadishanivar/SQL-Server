import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.sample import build_demo_snapshot
from documentation.markdown_generator import (
    generate_database_documentation,
    generate_relationships_documentation,
    write_documentation,
)


class TestDocumentation(unittest.TestCase):
    def setUp(self):
        self.snap = build_demo_snapshot()

    def test_database_doc_contains_sections(self):
        doc = generate_database_documentation(self.snap)
        for needle in [
            "Hesabha", "FactHesabdari", "Foreign Keys", "Primary Keys",
            "nvarchar(20)", "decimal(18,3)", "decimal(18,2)", "Stored Procedures",
        ]:
            self.assertIn(needle, doc, msg=f"missing {needle!r}")

    def test_relationships_doc(self):
        rel = generate_relationships_documentation(self.snap)
        self.assertIn("FK_FactorB_FactorH", rel)
        self.assertIn("FactorB", rel)
        self.assertIn("Ashkhas", rel)

    def test_partial_snapshot_does_not_crash(self):
        partial = {"sections": {}, "generated_at": "x", "source": "test"}
        doc = generate_database_documentation(partial)
        self.assertIn("Database Full Documentation", doc)
        rel = generate_relationships_documentation(partial)
        self.assertIn("Relationship Map", rel)

    def test_write_documentation(self):
        d = tempfile.mkdtemp()
        paths = write_documentation(self.snap, d)
        self.assertEqual(len(paths), 3)
        for p in paths:
            self.assertTrue(os.path.exists(p), p)
        # the produced markdown must be re-parseable by the generator's loader
        from database.inspector import snapshot_from_json
        reloaded = snapshot_from_json(paths[2])
        self.assertEqual(reloaded["software"], "Holoo")


if __name__ == "__main__":
    unittest.main()
