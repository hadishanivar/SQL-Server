"""Headless regression tests for the live display's baseline boundary."""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _load_live_changes_frame():
    """Import the frame without creating a GUI, even in minimal test sandboxes."""
    try:
        from interface.live_changes import LiveChangesFrame
        return LiveChangesFrame
    except ModuleNotFoundError as exc:
        if exc.name != "tkinter":
            raise

    # The production desktop uses real Tkinter.  These import-only stubs let
    # the display-state methods be tested on headless Python installations.
    tk = types.ModuleType("tkinter")
    tk.Misc = object
    tk.Tk = object
    tk.StringVar = object
    ttk = types.ModuleType("tkinter.ttk")
    ttk.Frame = object
    messagebox = types.ModuleType("tkinter.messagebox")
    tk.ttk = ttk
    tk.messagebox = messagebox
    modules = {
        "tkinter": tk,
        "tkinter.ttk": ttk,
        "tkinter.messagebox": messagebox,
    }
    with patch.dict(sys.modules, modules):
        from interface.live_changes import LiveChangesFrame
        return LiveChangesFrame


LiveChangesFrame = _load_live_changes_frame()


class FakeTree:
    def __init__(self):
        self.rows = []

    def get_children(self):
        return list(self.rows)

    def delete(self, item):
        self.rows.remove(item)

    def insert(self, _parent, _where, values):
        self.rows.append(values)


class FakeWidget:
    def configure(self, **_kwargs):
        pass


def event_payload(table: str, old: int = 1, new: int = 2) -> dict:
    return {
        "table": table,
        "operation": "UPDATE",
        "pk_values": {"ID": 1},
        "changes": [{"column": "Amount", "old": old, "new": new}],
    }


class LiveChangesDisplayTests(unittest.TestCase):
    def make_frame(self):
        frame = LiveChangesFrame.__new__(LiveChangesFrame)
        frame.tree = FakeTree()
        frame.status = FakeWidget()
        frame.start_btn = FakeWidget()
        frame.stop_btn = FakeWidget()
        frame._display_events = []
        frame._accept_changes = False
        return frame

    def test_only_current_baseline_changes_are_displayed(self):
        frame = self.make_frame()
        frame._on_change(event_payload("BeforeConnection"))
        self.assertEqual(frame._display_events, [])

        # Simulate a row from an earlier session, then reconnect.
        frame._accept_changes = True
        frame._on_change(event_payload("OldSession"))
        self.assertEqual(len(frame.tree.rows), 1)
        frame._on_db_connected({})
        self.assertEqual(frame._display_events, [])
        self.assertEqual(frame.tree.rows, [])
        self.assertFalse(frame._accept_changes)

        frame._on_monitor_started({})
        frame._on_change(event_payload("AfterBaseline"))
        self.assertEqual(
            [event.table for event in frame._display_events], ["AfterBaseline"]
        )
        self.assertEqual(len(frame.tree.rows), 1)

        frame._on_monitor_stopped({})
        frame._on_change(event_payload("AfterStop"))
        self.assertEqual(
            [event.table for event in frame._display_events], ["AfterBaseline"]
        )

    def test_from_now_button_clears_old_rows_and_waits_for_new_run(self):
        frame = self.make_frame()
        frame._accept_changes = True
        frame._on_change(event_payload("OldTable"))
        self.assertEqual(len(frame.tree.rows), 1)

        class Engine:
            def start(self):
                pass

        frame.engine = Engine()
        frame.start_monitor()
        self.assertEqual(frame._display_events, [])
        self.assertFalse(frame._accept_changes)

        # Events arriving before the new run boundary are not historical rows.
        frame._on_change(event_payload("BeforeBaseline"))
        self.assertEqual(frame._display_events, [])
        frame._on_monitor_started({})
        frame._on_change(event_payload("ChangedTable"))
        self.assertEqual([event.table for event in frame._display_events], ["ChangedTable"])
        self.assertEqual(frame.tree.rows[0][1], "ChangedTable")
        self.assertEqual(frame.tree.rows[0][3], "ID=1")
        self.assertEqual(frame.tree.rows[0][4], "Amount")

    def test_latest_value_per_record_and_field_is_retained(self):
        frame = self.make_frame()
        frame._on_monitor_started({})
        frame._on_change(event_payload("Invoice", old=1, new=2))
        frame._on_change(event_payload("Invoice", old=2, new=3))
        self.assertEqual(len(frame.tree.rows), 1)
        self.assertIn("2 → 3", frame.tree.rows[0][5])

    def test_schema_history_keeps_create_and_drop_events(self):
        frame = self.make_frame()
        frame._on_monitor_started({})
        for operation in ("CREATE_TABLE", "DROP_TABLE"):
            frame._on_change({
                "table": "Temporary",
                "operation": operation,
                "changes": [{"column": "__table__", "old": None, "new": "Temporary"}],
            })
        self.assertCountEqual(
            [row[2] for row in frame.tree.rows], ["DROP_TABLE", "CREATE_TABLE"]
        )

    def test_schema_events_are_rendered_as_object_changes(self):
        frame = self.make_frame()
        frame._on_monitor_started({})
        frame._on_change({
            "table": "Invoice", "operation": "ADD_COLUMN",
            "changes": [{"column": "Title", "old": None, "new": {"data_type": "nvarchar"}}],
        })
        frame._on_change({
            "table": "Invoice", "operation": "CREATE_TABLE",
            "changes": [{"column": "__table__", "old": None, "new": "Invoice"}],
        })
        self.assertTrue(any(row[2] == "ADD_COLUMN" and row[4] == "Title"
                            for row in frame.tree.rows))
        self.assertTrue(any(row[2] == "CREATE_TABLE" and row[4] == "table"
                            for row in frame.tree.rows))


if __name__ == "__main__":
    unittest.main()
