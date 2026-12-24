import unittest
from types import SimpleNamespace

from database.inspector import READ_ONLY_QUERIES, fetch_structure, run_query


class FakeCursor:
    def __init__(self, headers=None, rows=None, sql=None):
        self.headers = headers or []
        self.rows = rows or []
        self.sql = sql
        self.executed = []
        self.closed = False

    @property
    def description(self):
        return [SimpleNamespace(name=h) for h in self.headers]

    def execute(self, sql):
        self.sql = sql
        self.executed.append(sql)
        return self

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, cursors):
        self.cursors = list(cursors)
        self.closed = False

    def cursor(self):
        return self.cursors.pop(0)

    def close(self):
        self.closed = True


class InspectorTests(unittest.TestCase):
    def test_every_query_is_a_single_select(self):
        for key, sql in READ_ONLY_QUERIES:
            self.assertTrue(sql.lstrip().upper().startswith("SELECT"), key)
            body = sql.strip().rstrip(";")
            self.assertNotIn(";", body, key)
            upper = sql.upper()
            for banned in ("INSERT", "UPDATE", "DELETE", "MERGE", "DROP",
                           "ALTER", "CREATE", "TRUNCATE", "EXEC", "GRANT"):
                self.assertNotIn(f" {banned} ", upper, f"{key} must not contain {banned}")

    def test_run_query_rejects_non_select(self):
        with self.assertRaises(ValueError):
            run_query(FakeCursor(), "UPDATE dbo.T SET x = 1")
        with self.assertRaises(ValueError):
            run_query(FakeCursor(), "SELECT 1; DROP TABLE dbo.T")

    def test_run_query_returns_headers_and_rows(self):
        cursor = FakeCursor(headers=["A", "B"], rows=[(1, "x"), (2, None)])
        result = run_query(cursor, "SELECT 1 AS A, 2 AS B")
        self.assertEqual(result["headers"], ["A", "B"])
        self.assertEqual(result["rows"], [(1, "x"), (2, None)])
        self.assertEqual(cursor.executed, ["SELECT 1 AS A, 2 AS B"])

    def test_fetch_structure_covers_all_sections_and_closes_cursors(self):
        cursors = [FakeCursor(headers=[f"h{i}"], rows=[(i,)])
                   for i in range(len(READ_ONLY_QUERIES))]
        conn = FakeConnection(cursors)
        structure = fetch_structure(conn)
        self.assertEqual(list(structure.keys()), [k for k, _ in READ_ONLY_QUERIES])
        for i, (key, _) in enumerate(READ_ONLY_QUERIES):
            self.assertEqual(structure[key]["headers"], [f"h{i}"])
            self.assertEqual(structure[key]["rows"], [(i,)])
        # every cursor must be closed after use
        for cursor in cursors:
            self.assertTrue(cursor.closed)


if __name__ == "__main__":
    unittest.main()
