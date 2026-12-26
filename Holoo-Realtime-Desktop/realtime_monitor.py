"""Standalone, read-only polling monitor for SQL Server.

This module is intentionally independent from the existing web app and the
Holoo-Live-Monitor package.  It takes a baseline when it starts and reports
only subsequent changes.  It never creates triggers, installs CDC, or executes
INSERT/UPDATE/DELETE statements.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable


SnapshotKey = tuple[Any, ...]
Snapshot = dict[SnapshotKey, dict[str, Any]]


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _hashable(value: Any) -> Any:
    """Make SQL values usable as dictionary keys without changing their values."""
    if isinstance(value, dict):
        return tuple(sorted((str(k), _hashable(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_hashable(v) for v in value)
    try:
        hash(value)
    except TypeError:
        return repr(value)
    return value


def quote_identifier(value: str) -> str:
    return "[" + value.replace("]", "]]" ) + "]"


@dataclass
class TableTarget:
    schema: str
    table: str
    primary_key: tuple[str, ...] = ()
    max_rows: int = 500

    def __post_init__(self) -> None:
        self.schema = self.schema.strip()
        self.table = self.table.strip()
        self.primary_key = tuple(self.primary_key)
        self.max_rows = int(self.max_rows)
        if not self.schema or not self.table:
            raise ValueError("Schema and table are required.")
        if not 1 <= self.max_rows <= 10000:
            raise ValueError("max_rows must be between 1 and 10000.")
        if len(set(self.primary_key)) != len(self.primary_key):
            raise ValueError("Primary key columns must be unique.")

    @property
    def key(self) -> tuple[str, str]:
        return self.schema, self.table

    @classmethod
    def parse(cls, value: str, max_rows: int = 500) -> TableTarget:
        """Parse the simple UI form ``schema.table``.

        The UI deliberately supports ordinary SQL identifiers.  Bracketed
        identifiers containing dots can be constructed through TableTarget.
        """
        parts = value.strip().rsplit(".", 1)
        if len(parts) != 2 or not all(part.strip() for part in parts):
            raise ValueError(f"Invalid table target: {value!r}; use schema.table.")
        return cls(parts[0].strip(), parts[1].strip(), max_rows=max_rows)


@dataclass(frozen=True)
class Change:
    schema: str
    table: str
    operation: str
    key: dict[str, Any]
    column: str
    old: Any
    new: Any
    detected_at: str

    @property
    def identity(self) -> tuple[Any, ...]:
        return self.schema, self.table, _hashable(self.key), self.column

    @property
    def key_display(self) -> str:
        return ", ".join(f"{key}={value}" for key, value in self.key.items())

    @property
    def table_display(self) -> str:
        return f"{self.schema}.{self.table}"


class SnapshotLimitError(RuntimeError):
    """Raised instead of silently monitoring a truncated table snapshot."""


def discover_primary_key(connection: Any, target: TableTarget) -> tuple[str, ...]:
    """Read PK columns from SQL Server catalogue views; no schema changes."""
    if target.primary_key:
        return target.primary_key
    query = """
        SELECT c.name
        FROM sys.tables t
        JOIN sys.schemas s ON s.schema_id=t.schema_id
        JOIN sys.indexes i ON i.object_id=t.object_id AND i.is_primary_key=1
        JOIN sys.index_columns ic
          ON ic.object_id=i.object_id AND ic.index_id=i.index_id
        JOIN sys.columns c
          ON c.object_id=ic.object_id AND c.column_id=ic.column_id
        WHERE s.name=? AND t.name=? AND ic.key_ordinal>0
        ORDER BY ic.key_ordinal
    """
    rows = connection.cursor().execute(query, target.schema, target.table).fetchall()
    primary_key = tuple(str(row[0]) for row in rows)
    if not primary_key:
        raise ValueError(
            f"{target.schema}.{target.table} has no primary key; "
            "a primary key is required for safe change detection."
        )
    return primary_key


def read_snapshot(connection: Any, target: TableTarget) -> Snapshot:
    """Read at most max_rows rows, refusing to silently truncate a table."""
    if not target.primary_key:
        raise ValueError(f"No primary key configured for {target.schema}.{target.table}.")
    order = ", ".join(quote_identifier(column) for column in target.primary_key)
    # The validated integer is interpolated, never a user-supplied SQL fragment.
    query = (
        f"SELECT TOP {target.max_rows + 1} * "
        f"FROM {quote_identifier(target.schema)}.{quote_identifier(target.table)} "
        f"ORDER BY {order}"
    )
    cursor = connection.cursor()
    cursor.execute(query)
    if not cursor.description:
        raise RuntimeError(f"No columns returned for {target.schema}.{target.table}.")
    columns = [description[0] for description in cursor.description]
    missing = [column for column in target.primary_key if column not in columns]
    if missing:
        raise ValueError(f"Primary key columns not returned: {', '.join(missing)}")
    rows = cursor.fetchall()
    if len(rows) > target.max_rows:
        raise SnapshotLimitError(
            f"{target.schema}.{target.table} exceeds the {target.max_rows}-row "
            "safety limit. Choose a smaller table or raise the limit deliberately."
        )

    snapshot: Snapshot = {}
    for row in rows:
        values = dict(zip(columns, row))
        if any(values[column] is None for column in target.primary_key):
            raise ValueError("Primary key columns cannot contain NULL.")
        key = tuple(_hashable(values[column]) for column in target.primary_key)
        if key in snapshot:
            raise ValueError("Duplicate primary key values in snapshot.")
        snapshot[key] = values
    return snapshot


def _ordered_keys(keys: Any) -> list[SnapshotKey]:
    # repr avoids trying to compare unlike SQL value types.
    return sorted(keys, key=repr)


def diff_snapshots(
    target: TableTarget, before: Snapshot, after: Snapshot
) -> list[Change]:
    """Return changed columns only; INSERT/DELETE include their row's columns."""
    if not target.primary_key:
        raise ValueError("A primary key is required for diffing.")
    timestamp = _now()
    changes: list[Change] = []
    before_keys = set(before)
    after_keys = set(after)

    for key in _ordered_keys(before_keys - after_keys):
        key_values = dict(zip(target.primary_key, key))
        for column in sorted(before[key]):
            changes.append(Change(
                target.schema, target.table, "DELETE", key_values, column,
                before[key][column], None, timestamp,
            ))

    for key in _ordered_keys(after_keys - before_keys):
        key_values = dict(zip(target.primary_key, key))
        for column in sorted(after[key]):
            changes.append(Change(
                target.schema, target.table, "INSERT", key_values, column,
                None, after[key][column], timestamp,
            ))

    for key in _ordered_keys(before_keys & after_keys):
        old_row, new_row = before[key], after[key]
        key_values = dict(zip(target.primary_key, key))
        for column in sorted(set(old_row) | set(new_row)):
            old_value = old_row.get(column)
            new_value = new_row.get(column)
            if old_value != new_value:
                changes.append(Change(
                    target.schema, target.table, "UPDATE", key_values, column,
                    old_value, new_value, timestamp,
                ))
    return changes


class PollingMonitor:
    """Background, read-only poller with a post-start baseline.

    ``connection_factory`` must return a new DB-API connection for each poll.
    The first successful poll establishes a baseline and returns no changes.
    ``clear_display`` clears only the in-memory latest-change view; it does not
    reset the baseline and never writes to the database.
    """

    def __init__(
        self,
        connection_factory: Callable[[], Any],
        targets: list[TableTarget],
        interval_seconds: float = 5.0,
        on_change: Callable[[list[Change]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ) -> None:
        if not targets:
            raise ValueError("At least one table is required.")
        if float(interval_seconds) < 1:
            raise ValueError("Polling interval must be at least one second.")
        self.connection_factory = connection_factory
        self.targets = list(targets)
        self.interval_seconds = float(interval_seconds)
        self.on_change = on_change
        self.on_status = on_status
        self.on_error = on_error
        self._snapshots: dict[tuple[str, str], Snapshot] = {}
        self._latest: dict[tuple[Any, ...], Change] = {}
        self._ready = False
        self._running = False
        self._display_generation = 0
        self._lock = threading.RLock()
        self._poll_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    @staticmethod
    def _notify(callback: Callable[..., None] | None, *args: Any) -> None:
        if callback is not None:
            try:
                callback(*args)
            except Exception:
                # A UI callback must not terminate database monitoring.
                pass

    def _capture_all(self) -> dict[tuple[str, str], Snapshot]:
        connection = self.connection_factory()
        try:
            result: dict[tuple[str, str], Snapshot] = {}
            for target in self.targets:
                if not target.primary_key:
                    target.primary_key = discover_primary_key(connection, target)
                result[target.key] = read_snapshot(connection, target)
            return result
        finally:
            connection.close()

    def poll_once(self) -> list[Change]:
        """Capture once; the first call is a baseline and returns no changes."""
        with self._poll_lock:
            current = self._capture_all()
            with self._lock:
                if not self._ready:
                    self._snapshots = current
                    self._ready = True
                    return []
                previous = self._snapshots
                changes: list[Change] = []
                for target in self.targets:
                    changes.extend(diff_snapshots(
                        target, previous.get(target.key, {}), current[target.key]
                    ))
                self._snapshots = current
                for change in changes:
                    self._latest[change.identity] = change
                generation = self._display_generation
            if changes and generation == self._display_generation:
                self._notify(self.on_change, changes)
            return changes

    def latest_changes(self) -> list[Change]:
        with self._lock:
            return sorted(
                self._latest.values(), key=lambda change: change.detected_at, reverse=True
            )

    def clear_display(self) -> None:
        with self._lock:
            self._latest.clear()
            self._display_generation += 1

    def _run(self) -> None:
        failed = False
        try:
            self._notify(self.on_status, "initializing")
            self.poll_once()  # baseline: existing values are not reported as changes
            self._notify(self.on_status, "running")
            while not self._stop_event.wait(self.interval_seconds):
                self.poll_once()
        except Exception as exc:  # surfaced to the UI, never written to SQL Server
            failed = True
            self._notify(self.on_error, exc)
        finally:
            with self._lock:
                self._running = False
                self._ready = False
            self._notify(self.on_status, "error" if failed else "stopped")

    def start(self) -> None:
        with self._lock:
            if self._running:
                raise RuntimeError("Monitor is already running.")
            self._stop_event.clear()
            self._running = True
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=6)
        with self._lock:
            self._thread = None

    close = stop
