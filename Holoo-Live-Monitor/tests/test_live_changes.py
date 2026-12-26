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

    def test_latest_value_per_record_and_field_is_retained(self):
        frame = self.make_frame()
        frame._on_monitor_started({})
        frame._on_change(event_payload("Invoice", old=1, new=2))
        frame._on_change(event_payload("Invoice", old=2, new=3))
        self.assertEqual(len(frame.tree.rows), 1)
        self.assertIn("2 → 3", frame.tree.rows[0][5])


if __name__ == "__main__":
    unittest.main()
