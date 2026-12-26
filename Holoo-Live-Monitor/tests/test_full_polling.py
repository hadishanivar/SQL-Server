"""Whole-database polling tests using an in-memory SQL Server double."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitoring.event_reader import (  # noqa: E402
    OP_ADD_COLUMN,
    OP_ALTER_COLUMN,
    OP_CREATE_TABLE,
    OP_DELETE,
    OP_DROP_COLUMN,
    OP_DROP_TABLE,
    OP_INSERT,
    OP_UPDATE,
    ChangeEvent,
)
from monitoring.full_polling import (  # noqa: E402
    ROW_NUMBER_ALIAS,
    ColumnSchema,
    FullDatabasePoller,
    TableSchema,
    diff_schema,
    diff_unkeyed_snapshots,
)

METADATA_COLUMNS = [
    "SchemaName", "TableName", "ColumnName", "DataType", "MaxLength",
    "Precision", "Scale", "IsNullable", "IsIdentity", "IsComputed",
    "PrimaryKeyOrdinal",
]


def column(
    name: str,
    data_type: str = "int",
    *,
    primary_key: bool = False,
    ordinal: int = 0,
    nullable: bool = False,
) -> ColumnSchema:
    return ColumnSchema(
        name=name,
        data_type=data_type,
        primary_key=primary_key,
        key_ordinal=ordinal,
        nullable=nullable,
    )


def table(name: str, columns: list[ColumnSchema], schema: str = "dbo") -> TableSchema:
    return TableSchema(schema, name, tuple(columns))


class FakeDatabase:
    def __init__(self):
        self.tables = {}
        self.queries = []

    def set_table(self, schema: TableSchema, rows: list[dict]):
        self.tables[schema.key] = {
            "schema": schema,
            "rows": [dict(row) for row in rows],
        }

    def rows(self, schema: TableSchema) -> list[dict]:
        return self.tables[schema.key]["rows"]

    def metadata_rows(self) -> list[dict]:
        result = []
        for entry in self.tables.values():
            schema = entry["schema"]
            primary_key = schema.primary_key
            for item in schema.columns:
                result.append({
                    "SchemaName": schema.schema,
                    "TableName": schema.name,
                    "ColumnName": item.name,
                    "DataType": item.data_type,
                    "MaxLength": item.max_length,
                    "Precision": item.precision,
                    "Scale": item.scale,
                    "IsNullable": item.nullable,
                    "IsIdentity": item.identity,
                    "IsComputed": item.computed,
                    "PrimaryKeyOrdinal": (
                        primary_key.index(item.name) + 1
                        if item.name in primary_key else None
                    ),
                })
        return result


class FakeCursor:
    def __init__(self, database: FakeDatabase):
        self.database = database
        self.description = []
        self.rows = []

    def execute(self, query, *params):
        self.database.queries.append(query)
        if "FROM sys.tables" in query:
            self.description = [(name,) for name in METADATA_COLUMNS]
            self.rows = [
                tuple(item.get(name) for name in METADATA_COLUMNS)
                for item in self.database.metadata_rows()
            ]
            return self

        for key, entry in self.database.tables.items():
            qualified = f"[{key[0]}].[{key[1]}]"
            if qualified not in query:
                continue
            schema = entry["schema"]
            names = [item.name for item in schema.columns]
            rows = entry["rows"]
            if "ROW_NUMBER()" in query:
                primary_key = schema.primary_key
                ordered = sorted(
                    rows, key=lambda row: tuple(row[name] for name in primary_key)
                )
                start, end = params
                selected = ordered[start:end]
                self.description = [(ROW_NUMBER_ALIAS,)] + [(name,) for name in names]
                self.rows = [
                    (start + index + 1, *(row[name] for name in names))
                    for index, row in enumerate(selected)
                ]
            else:
                self.description = [(name,) for name in names]
                self.rows = [tuple(row[name] for name in names) for row in rows]
            return self
        raise AssertionError(f"Unexpected query: {query}")

    def fetchall(self):
        return list(self.rows)


class FakeConnection:
    def __init__(self, database: FakeDatabase):
        self.database = database

    def cursor(self):
        return FakeCursor(self.database)

    def close(self):
        pass


class FullDatabasePollingTests(unittest.TestCase):
    def make_poller(self, database: FakeDatabase, page_size: int = 2):
        return FullDatabasePoller(
            connection_factory=lambda: FakeConnection(database),
            page_size=page_size,
        )

    def test_baseline_paginates_and_reports_all_row_operations(self):
        database = FakeDatabase()
        invoice = table("Invoice", [
            column("ID", primary_key=True, ordinal=1),
            column("Amount"),
            column("Title", "nvarchar"),
        ])
        database.set_table(invoice, [
            {"ID": 1, "Amount": 10, "Title": "one"},
            {"ID": 2, "Amount": 20, "Title": "two"},
            {"ID": 3, "Amount": 30, "Title": "three"},
        ])
        poller = self.make_poller(database)

        self.assertEqual(poller.poll(), [])  # complete baseline, no old events
        self.assertEqual(len(poller.row_snapshots[invoice.key].rows), 3)

        rows = database.rows(invoice)
        rows[0]["Amount"] = 11
        rows.pop(1)  # DELETE ID=2
        rows.append({"ID": 4, "Amount": 40, "Title": "four"})
        events = poller.poll()
        by_operation = {event.operation: event for event in events}
        self.assertEqual(set(by_operation), {OP_UPDATE, OP_INSERT, OP_DELETE})
        self.assertEqual(by_operation[OP_UPDATE].changed_columns, ["Amount"])
        self.assertEqual(by_operation[OP_UPDATE].pk_values, {"ID": 1})
        self.assertEqual(by_operation[OP_INSERT].pk_values, {"ID": 4})
        self.assertEqual(by_operation[OP_DELETE].pk_values, {"ID": 2})

    def test_only_changed_tables_are_emitted_after_baseline(self):
        database = FakeDatabase()
        changed = table("ChangedTable", [
            column("ID", primary_key=True, ordinal=1), column("Amount")
        ])
        unchanged = table("UnchangedTable", [
            column("ID", primary_key=True, ordinal=1), column("Amount")
        ])
        database.set_table(changed, [{"ID": 1, "Amount": 10}])
        database.set_table(unchanged, [{"ID": 1, "Amount": 20}])
        poller = self.make_poller(database)
        poller.poll()

        database.rows(changed)[0]["Amount"] = 11
        events = poller.poll()
        self.assertEqual(len(poller.row_snapshots), 2)  # both tables were read
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].table, "ChangedTable")
        self.assertEqual(events[0].changed_columns, ["Amount"])
        self.assertFalse(any(event.table == "UnchangedTable" for event in events))

    def test_schema_changes_and_new_tables_are_monitored(self):
        database = FakeDatabase()
        invoice = table("Invoice", [column("ID", primary_key=True, ordinal=1), column("Amount")])
        old = table("OldTable", [column("ID", primary_key=True, ordinal=1)])
        database.set_table(invoice, [{"ID": 1, "Amount": 10}])
        database.set_table(old, [{"ID": 1}])
        poller = self.make_poller(database)
        poller.poll()

        changed_invoice = table("Invoice", [
            column("ID", primary_key=True, ordinal=1),
            column("Amount", "nvarchar"),
            column("Title", "nvarchar", nullable=True),
        ])
        database.set_table(changed_invoice, [
            {"ID": 1, "Amount": "10", "Title": "new"},
        ])
        new_table = table("NewTable", [column("ID", primary_key=True, ordinal=1)])
        database.set_table(new_table, [{"ID": 1}])
        del database.tables[old.key]

        events = poller.poll()
        operations = {event.operation for event in events}
        self.assertIn(OP_ALTER_COLUMN, operations)
        self.assertIn(OP_ADD_COLUMN, operations)
        self.assertIn(OP_CREATE_TABLE, operations)
        self.assertIn(OP_DROP_TABLE, operations)
        # The changed table gets a fresh row baseline rather than false row
        # updates caused solely by its new/removed columns.
        self.assertFalse(any(event.operation in {OP_INSERT, OP_UPDATE, OP_DELETE}
                             and event.table == "Invoice" for event in events))
        for event in events:
            self.assertEqual(ChangeEvent.from_json(event.to_json()).operation, event.operation)

        self.assertEqual(poller.poll(), [])  # new schema/rows are now baseline
        new_table_with_value = table(
            "NewTable", [column("ID", primary_key=True, ordinal=1), column("Value")]
        )
        database.set_table(new_table_with_value, [{"ID": 1, "Value": "before"}])
        poller.poll()  # schema baseline for the added Value column
        database.rows(new_table_with_value)[0]["Value"] = "after"
        update_events = poller.poll()
        self.assertTrue(any(event.operation == OP_UPDATE and event.table == "NewTable"
                            for event in update_events))

        # Dropping a column is reported independently on a later schema poll.
        database.set_table(table("NewTable", [column("ID", primary_key=True, ordinal=1)]),
                           [{"ID": 1}])
        self.assertIn(OP_DROP_COLUMN, {event.operation for event in poller.poll()})

    def test_same_table_name_in_different_schemas_is_tracked_separately(self):
        database = FakeDatabase()
        dbo = table("Item", [column("ID", primary_key=True, ordinal=1), column("Value")], "dbo")
        sales = table("Item", [column("ID", primary_key=True, ordinal=1), column("Value")], "sales")
        database.set_table(dbo, [{"ID": 1, "Value": 10}])
        database.set_table(sales, [{"ID": 1, "Value": 20}])
        poller = self.make_poller(database)
        poller.poll()
        database.rows(sales)[0]["Value"] = 21
        events = poller.poll()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].schema, "sales")
        self.assertEqual(events[0].table, "Item")

    def test_schema_and_row_changes_in_the_same_poll_are_both_reported(self):
        database = FakeDatabase()
        old = table("Invoice", [
            column("ID", primary_key=True, ordinal=1),
            column("Amount"),
            column("Note", "nvarchar"),
        ])
        database.set_table(old, [{"ID": 1, "Amount": 10, "Note": "same"}])
        poller = self.make_poller(database)
        poller.poll()

        new = table("Invoice", [
            column("ID", primary_key=True, ordinal=1),
            column("Amount"),
            column("Note", "nvarchar"),
            column("Extra", "nvarchar", nullable=True),
        ])
        database.set_table(new, [
            {"ID": 1, "Amount": 11, "Note": "same", "Extra": "new"},
        ])
        events = poller.poll()
        self.assertIn(OP_ADD_COLUMN, {event.operation for event in events})
        update = next(event for event in events if event.operation == OP_UPDATE)
        self.assertEqual(update.changed_columns, ["Amount"])
        self.assertEqual(poller.poll(), [])

    def test_primary_key_change_does_not_hide_row_changes(self):
        database = FakeDatabase()
        old = table("Item", [
            column("ID", primary_key=True, ordinal=1),
            column("Value"),
        ])
        database.set_table(old, [{"ID": 1, "Value": 10}])
        poller = self.make_poller(database)
        poller.poll()

        new = table("Item", [
            column("ID"),
            column("Code", primary_key=True, ordinal=1),
            column("Value"),
        ])
        database.set_table(new, [{"ID": 1, "Code": 7, "Value": 11}])
        events = poller.poll()
        operations = {event.operation for event in events}
        self.assertIn(OP_ALTER_COLUMN, operations)
        self.assertIn(OP_DELETE, operations)
        self.assertIn(OP_INSERT, operations)
        self.assertTrue(any("primary key changed" in warning for warning in poller.warnings))
        self.assertEqual(poller.poll(), [])

    def test_internal_row_number_alias_does_not_overwrite_user_column(self):
        database = FakeDatabase()
        odd = table("Odd", [
            column("ID", primary_key=True, ordinal=1),
            column(ROW_NUMBER_ALIAS, "nvarchar"),
        ])
        database.set_table(odd, [{"ID": 1, ROW_NUMBER_ALIAS: "user-value"}])
        poller = self.make_poller(database)
        poller.poll()
        row = next(iter(poller.row_snapshots[odd.key].rows.values()))
        self.assertEqual(row[ROW_NUMBER_ALIAS], "user-value")
        self.assertNotIn(ROW_NUMBER_ALIAS + "_", row)

    def test_unkeyed_rows_are_not_silently_skipped(self):
        database = FakeDatabase()
        log = table("Log", [column("Message", "nvarchar")])
        database.set_table(log, [{"Message": "same"}, {"Message": "old"}])
        poller = self.make_poller(database)
        poller.poll()
        database.rows(log)[1]["Message"] = "new"
        database.rows(log).append({"Message": "extra"})

        events = poller.poll()
        self.assertEqual({event.operation for event in events}, {OP_DELETE, OP_INSERT})
        self.assertTrue(any("no primary key" in warning for warning in poller.warnings))
        self.assertTrue(all("__monitor_row_hash__" in event.pk_values for event in events))

        # Duplicate rows are counted rather than collapsed into one snapshot key.
        duplicate_events = diff_unkeyed_snapshots(
            log, [{"Message": "x"}, {"Message": "x"}], [{"Message": "x"}]
        )
        self.assertEqual(len(duplicate_events), 1)
        self.assertEqual(duplicate_events[0].operation, OP_DELETE)

    def test_schema_diff_and_read_only_queries(self):
        before = {
            ("dbo", "A"): table("A", [column("ID", primary_key=True, ordinal=1)]),
        }
        after = {
            ("dbo", "A"): table("A", [
                column("ID", primary_key=True, ordinal=1), column("Name", "nvarchar")
            ]),
            ("dbo", "B"): table("B", [column("ID", primary_key=True, ordinal=1)]),
        }
        events = diff_schema(before, after)
        self.assertEqual({event.operation for event in events}, {OP_ADD_COLUMN, OP_CREATE_TABLE})

        database = FakeDatabase()
        database.set_table(table("A", [column("ID", primary_key=True, ordinal=1)]), [{"ID": 1}])
        poller = self.make_poller(database)
        poller.poll()
        poller.poll()
        self.assertTrue(database.queries)
        for query in database.queries:
            self.assertTrue(query.lstrip().upper().startswith("SELECT"), query)


if __name__ == "__main__":
    unittest.main()
