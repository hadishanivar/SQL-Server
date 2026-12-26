"""Unit tests for read-only polling and MonitorEngine integration."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import event_manager as ev  # noqa: E402
from core.config import ConnectionConfig  # noqa: E402
from core.monitor_engine import MonitorEngine  # noqa: E402
from database.inspector import Inspector  # noqa: E402
from monitoring.change_detector import PollingStrategy  # noqa: E402
from monitoring.event_reader import (  # noqa: E402
    OP_CREATE_TABLE,
    OP_UPDATE,
    ChangeEvent,
    ColumnChange,
)
from monitoring.polling import TableTarget, diff_snapshots  # noqa: E402


class FakeCursor:
    def __init__(self, state):
        self.state = state
        self.description = [("ID",), ("Amount",), ("Title",)]
        self.query = ""

    def execute(self, query, *params):
        self.query = query
        self.state.setdefault("queries", []).append(query)
        return self

    def fetchall(self):
        return list(self.state["rows"])


class FakeConnection:
    def __init__(self, state):
        self.state = state

    def cursor(self):
        return FakeCursor(self.state)

    def close(self):
        self.state["closed"] = self.state.get("closed", 0) + 1


def make_schema():
    return SimpleNamespace(tables=[
        SimpleNamespace(
            schema="dbo", name="Invoice", primary_key=["ID"],
            approximate_row_count=1,
        )
    ])


class PollingTests(unittest.TestCase):
    def test_diff_only_contains_changed_columns(self):
        target = TableTarget("dbo", "Invoice", ("ID",), max_rows=10)
        before = {(1,): {"ID": 1, "Amount": 10, "Title": "same"}}
        after = {(1,): {"ID": 1, "Amount": 12, "Title": "same"}}
        events = diff_snapshots(target, before, after)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].operation, "UPDATE")
        self.assertEqual(len(events[0].changes), 1)
        self.assertEqual(events[0].changes[0].column, "Amount")
        self.assertEqual(events[0].changes[0].old, 10)
        self.assertEqual(events[0].changes[0].new, 12)

    def test_baseline_then_insert_update_and_reset(self):
        state = {"rows": [(1, 10, "same")]}
        strategy = PollingStrategy(
            connection_factory=lambda: FakeConnection(state),
            schema=make_schema(), max_rows_per_table=10,
        )
        self.assertEqual(strategy.poll(), [])  # baseline, not historical changes

        state["rows"] = [(1, 11, "same"), (2, 5, "new")]
        events = strategy.poll()
        self.assertEqual(len(events), 2)
        update = next(event for event in events if event.operation == "UPDATE")
        insert = next(event for event in events if event.operation == "INSERT")
        self.assertEqual(update.changed_columns, ["Amount"])
        self.assertEqual(insert.changed_columns, ["Amount", "ID", "Title"])

        strategy.reset()
        self.assertEqual(strategy.poll(), [])  # fresh baseline after reset

    def test_polling_executes_only_select_statements(self):
        state = {"rows": [(1, 10, "same")]}
        strategy = PollingStrategy(
            connection_factory=lambda: FakeConnection(state),
            schema=make_schema(), max_rows_per_table=10,
        )
        strategy.poll()
        state["rows"] = [(1, 11, "same")]
        strategy.poll()
        self.assertTrue(state["queries"])
        for query in state["queries"]:
            self.assertTrue(query.lstrip().upper().startswith("SELECT"), query)

    def test_delete_is_reported_with_old_values(self):
        state = {"rows": [(1, 10, "old")]}
        strategy = PollingStrategy(
            connection_factory=lambda: FakeConnection(state),
            schema=make_schema(), max_rows_per_table=10,
        )
        strategy.poll()
        state["rows"] = []
        events = strategy.poll()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].operation, "DELETE")
        self.assertEqual(events[0].changes[0].old, 10)
        self.assertIsNone(events[0].changes[0].new)


class InspectorConnectionTests(unittest.TestCase):
    def test_inspector_keeps_connection_open_until_close(self):
        class Connection:
            def __init__(self):
                self.close_count = 0

            def close(self):
                self.close_count += 1

        class ConnectionContext:
            def __init__(self, connection):
                self.connection = connection
                self.exit_count = 0

            def __enter__(self):
                return self.connection

            def __exit__(self, *args):
                self.exit_count += 1
                self.connection.close()

        connection = Connection()
        context = ConnectionContext(connection)
        config = ConnectionConfig(server="localhost", auth="windows", database="Holoo")
        with patch("database.inspector.connect", return_value=context):
            inspector = Inspector(config)
            self.assertEqual(connection.close_count, 0)
            inspector.close()
            self.assertEqual(context.exit_count, 1)
            self.assertEqual(connection.close_count, 1)
            inspector.close()  # idempotent
            self.assertEqual(connection.close_count, 1)


class FakeScheduler:
    def __init__(self):
        self.running = False
        self.task = None
        self.interval = None

    def start(self, interval, task):
        self.running = True
        self.interval = interval
        self.task = task

    def stop(self):
        self.running = False


class FakeStrategy:
    name = "polling"
    warnings = []

    def __init__(self):
        self.reset_count = 0
        self.poll_count = 0
        self.events = []

    def reset(self):
        self.reset_count += 1

    def poll(self):
        self.poll_count += 1
        return list(self.events)


class MonitorEngineTests(unittest.TestCase):
    def test_engine_starts_polling_and_publishes_events(self):
        config = ConnectionConfig(server="localhost", auth="windows", database="Holoo")
        bus = ev.EventManager()
        engine = MonitorEngine(config, bus)
        inspector = SimpleNamespace(database="Holoo")
        engine.attach_inspector(config, inspector, schema=make_schema())
        scheduler = FakeScheduler()
        engine.scheduler = scheduler
        strategy = FakeStrategy()
        engine._poll_strategy = strategy
        received = []
        bus.subscribe(ev.EVENT_CHANGE_DETECTED, received.append)

        engine.start(interval_seconds=2)
        self.assertTrue(scheduler.running)
        self.assertEqual(strategy.reset_count, 1)
        self.assertEqual(scheduler.interval, 2)

        strategy.events.append(ChangeEvent(
            table="Invoice", operation="UPDATE", pk_values={"ID": 1},
            changes=[ColumnChange(column="Amount", old=1, new=2)],
        ))
        scheduler.task()
        self.assertEqual(strategy.poll_count, 1)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["table"], "Invoice")
        engine.stop()
        self.assertFalse(scheduler.running)

    def test_engine_requires_a_selected_database(self):
        config = ConnectionConfig(server="localhost", auth="windows", database="")
        engine = MonitorEngine(config, ev.EventManager())
        engine.attach_inspector(config, SimpleNamespace(database=None))
        scheduler = FakeScheduler()
        engine.scheduler = scheduler
        with self.assertRaises(RuntimeError):
            engine.start()
        self.assertFalse(scheduler.running)

    def test_engine_publishes_start_before_an_immediate_poll(self):
        config = ConnectionConfig(server="localhost", auth="windows", database="Holoo")
        bus = ev.EventManager()
        engine = MonitorEngine(config, bus)
        engine.attach_inspector(config, SimpleNamespace(database="Holoo"))

        class ImmediateScheduler(FakeScheduler):
            def start(self, interval, task):
                super().start(interval, task)
                task()

        engine.scheduler = ImmediateScheduler()
        strategy = FakeStrategy()
        strategy.events.append(ChangeEvent(
            table="Invoice", operation=OP_UPDATE, pk_values={"ID": 1},
            changes=[ColumnChange(column="Amount", old=1, new=2)],
        ))
        engine._poll_strategy = strategy
        sequence = []
        bus.subscribe(ev.EVENT_MONITOR_STARTED, lambda _message: sequence.append("started"))
        bus.subscribe(ev.EVENT_CHANGE_DETECTED, lambda _message: sequence.append("change"))
        engine.start()
        self.assertEqual(sequence, ["started", "change"])

    def test_engine_enables_full_database_mode(self):
        config = ConnectionConfig(server="localhost", auth="windows", database="Holoo")
        bus = ev.EventManager()
        engine = MonitorEngine(config, bus)
        engine.attach_inspector(config, SimpleNamespace(database="Holoo"), schema=make_schema())
        engine.scheduler = FakeScheduler()
        with patch("core.monitor_engine.PollingStrategy") as strategy_class:
            strategy_class.return_value = FakeStrategy()
            engine.start()
        self.assertTrue(strategy_class.call_args.kwargs["full_database"])

    def test_engine_routes_schema_and_row_events_to_their_channels(self):
        config = ConnectionConfig(server="localhost", auth="windows", database="Holoo")
        bus = ev.EventManager()
        engine = MonitorEngine(config, bus)
        engine.attach_inspector(config, SimpleNamespace(database="Holoo"), schema=make_schema())
        scheduler = FakeScheduler()
        engine.scheduler = scheduler
        strategy = FakeStrategy()
        engine._poll_strategy = strategy
        row_events = []
        schema_events = []
        bus.subscribe(ev.EVENT_CHANGE_DETECTED, row_events.append)
        bus.subscribe(ev.EVENT_SCHEMA_CHANGE_DETECTED, schema_events.append)
        engine.start()
        strategy.events.extend([
            ChangeEvent(table="Invoice", operation=OP_UPDATE, pk_values={"ID": 1},
                        changes=[ColumnChange(column="Amount", old=1, new=2)]),
            ChangeEvent(table="Invoice", operation=OP_CREATE_TABLE,
                        changes=[ColumnChange(column="__table__", new="Invoice")]),
        ])
        scheduler.task()
        self.assertEqual(len(row_events), 1)
        self.assertEqual(len(schema_events), 1)
        self.assertEqual(schema_events[0]["operation"], OP_CREATE_TABLE)


if __name__ == "__main__":
    unittest.main()
