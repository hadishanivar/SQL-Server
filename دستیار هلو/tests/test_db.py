import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db

PRODUCT = {
    "name": "کالای نمونه",
    "code": "0101003",
    "sell_price": 65000,
    "buy_price": 50000,
    "unit_code": 1,
    "levy": 10,
    "scot": 0,
    "min_price": 60000,
    "max_price": 70000,
    "model": "Pen III 600",
    "manufacturer": "TNC",          # -> A_Country
    "place": "انبار مرکزي",
    "description": "Sample product for field test",
    "karton_code": "C600",
    "finish_date": "2026-12-28",
    "spec1": "White",
    "spec2": "Plastic",
    "spec10": "Box of 12",
}


class BuildRowTests(unittest.TestCase):
    def test_field_map_matches_guide(self):
        row = db.build_article_row(PRODUCT)
        self.assertEqual(row["A_Code"], "0101003")
        self.assertEqual(row["A_Code_C"], "0101003")       # both, always
        self.assertEqual(row["A_Name"], "کالای نمونه")
        self.assertEqual(row["Sel_Price"], 65000)
        self.assertEqual(row["FixedBuy_Price"], 50000)
        self.assertEqual(row["MinPrice"], 60000)
        self.assertEqual(row["MaxPrice"], 70000)
        self.assertEqual(row["Levy"], 10)
        self.assertEqual(row["scot"], 0)
        self.assertEqual(row["VahedCode"], 1)
        self.assertEqual(row["A_Country"], "TNC")          # سازنده
        self.assertEqual(row["Model"], "Pen III 600")
        self.assertEqual(row["Place"], "انبار مرکزي")
        self.assertEqual(row["Attribute"], "Sample product for field test")
        self.assertEqual(row["Karton_Code"], "C600")
        self.assertEqual(row["Finish_Date"], "2026-12-28")
        self.assertEqual(row["Other1"], "White")
        self.assertEqual(row["Other2"], "Plastic")
        self.assertEqual(row["Other10"], "Box of 12")
        self.assertEqual(row["TypeArt"], 12)
        self.assertEqual(row["IsActive"], 1)
        self.assertEqual(row["Exist"], 0)                  # stock via warehouse docs only
        self.assertNotIn("Exist2", row)                    # computed column
        self.assertNotIn("IncField", row)                  # internal counter: untouched unless required

    def test_required_incfield_from_template(self):
        row = db.build_article_row(PRODUCT, template={"IncField": 4, "TypeArt": 12},
                                   required_columns=["IncField", "A_Code"])
        self.assertEqual(row["IncField"], 4)

    def test_varchar50_truncation(self):
        row = db.build_article_row({**PRODUCT, "model": "x" * 80})
        self.assertEqual(len(row["Model"]), 50)

    def test_insert_sql_is_parameterized(self):
        row = db.build_article_row(PRODUCT)
        sql, params = db.insert_sql(row)
        self.assertNotIn("کالای نمونه", sql)   # values never enter the SQL text
        self.assertNotIn("65000", sql)
        self.assertEqual(sql.count("?"), len(params))
        self.assertIn("GETDATE()", sql)        # Creation_Date / Endeditdate
        self.assertIn("[A_Code_C]", sql)

    def test_resolve_unit(self):
        units = [{"code": 5, "name": "عدد"}, {"code": 9, "name": "بسته"}]
        self.assertEqual(db.resolve_unit({"unit_name": "بسته"}, units)["unit_code"], 9)
        self.assertIsNone(db.resolve_unit({}, units).get("unit_code"))  # asked explicitly, never assumed
        self.assertIsNone(db.resolve_unit({"unit_name": "ناموجود"}, units).get("unit_code"))
        self.assertEqual(db.resolve_unit({"unit_name": "عدد"}, None)["unit_code"], 1)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self._one = None
        self._all = []
        self.description = []
        self.rowcount = 0

    def execute(self, sql, *params):
        self.conn.sqls.append(sql)
        if "SELECT 1 FROM dbo.ARTICLE WHERE A_Code" in sql:
            self._one = (1,) if self.conn.exists else None
        elif "is_nullable" in sql:  # required columns
            self._all = [("IncField",), ("A_Code",)]
        elif "SELECT name FROM sys.columns" in sql:
            self._all = [(c,) for c in self.conn.columns]
        elif "SELECT TOP 1" in sql:
            self.description = [("IncField",), ("TypeArt",), ("A_Code",)]
            self._one = (4, 12, "0101002")
        elif sql.strip().upper().startswith("INSERT"):
            self.conn.insert_sql = sql
            self.conn.insert_params = params[0] if params else ()
            self.rowcount = 1
        return self

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._all


class FakeConn:
    def __init__(self, exists=False):
        self.exists = exists
        self.columns = {"A_Code", "A_Code_C", "A_Name", "IncField", "TypeArt",
                        "Creation_Date", "Endeditdate", "Exist"}
        self.sqls = []
        self.insert_sql = None
        self.insert_params = ()
        self.committed = False
        self.rolled_back = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


class InsertTests(unittest.TestCase):
    def test_insert_success_commits_merged_template(self):
        fake = FakeConn(exists=False)
        with mock.patch.object(db, "get_connection", return_value=fake):
            result = db.insert_article({"database": "Holoo1"}, PRODUCT, units=[{"code": 1, "name": "عدد"}])
        self.assertEqual(result, {"code": "0101003", "name": "کالای نمونه"})
        self.assertTrue(fake.committed)
        self.assertFalse(fake.rolled_back)
        self.assertIn("[IncField]", fake.insert_sql)   # required column from template
        self.assertIn("0101003", fake.insert_params)   # parameter, not literal SQL
        self.assertNotIn("0101003", fake.insert_sql)

    def test_duplicate_code_rejected_without_insert(self):
        fake = FakeConn(exists=True)
        with mock.patch.object(db, "get_connection", return_value=fake):
            with self.assertRaises(ValueError):
                db.insert_article({"database": "Holoo1"}, PRODUCT)
        self.assertIsNone(fake.insert_sql)
        self.assertTrue(fake.rolled_back)

    def test_missing_required_values(self):
        with self.assertRaises(ValueError):
            db.insert_article({}, {"code": "1", "sell_price": 5})
