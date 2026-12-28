"""Read-only SQL Server snapshot polling and row diffing.

The first successful poll is a baseline and emits no events. Later polls
emit ChangeEvent objects containing only changed columns for UPDATEs. No
schema or data modification is performed by this module.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Iterable

from monitoring.event_reader import (
    OP_DELETE,
    OP_INSERT,
    OP_UPDATE,
    SOURCE_POLL,
    ChangeEvent,
    ColumnChange,
)

SnapshotKey = tuple[Any, ...]
Snapshot = dict[SnapshotKey, dict[str, Any]]


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _hashable(value: Any) -> Any:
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


class SnapshotLimitError(RuntimeError):
    """Raised rather than silently monitoring a truncated table."""


def discover_primary_key(connection: Any, target: TableTarget) -> tuple[str, ...]:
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
    return tuple(str(row[0]) for row in rows)


def read_snapshot(connection: Any, target: TableTarget) -> Snapshot:
    if not target.primary_key:
        raise ValueError(f"No primary key configured for {target.schema}.{target.table}.")
    order = ", ".join(quote_identifier(column) for column in target.primary_key)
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
            f"{target.schema}.{target.table} exceeds the {target.max_rows}-row safety limit."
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
    return sorted(keys, key=repr)


def _event(
    target: TableTarget,
    operation: str,
    key_values: dict[str, Any],
    column: str,
    old: Any,
    new: Any,
    timestamp: str,
) -> ChangeEvent:
    return ChangeEvent(
        table=target.table,
        schema=target.schema,
        operation=operation,
        detected_at=timestamp,
        pk_values=dict(key_values),
        changes=[ColumnChange(column=column, old=old, new=new)],
        source=SOURCE_POLL,
    )


def _group_events(events: Iterable[ChangeEvent]) -> list[ChangeEvent]:
    grouped: dict[tuple[Any, ...], ChangeEvent] = {}
    for event in events:
        identity = (
            event.schema, event.table, event.operation,
            _hashable(event.pk_values), event.detected_at,
        )
        if identity not in grouped:
            grouped[identity] = event
        else:
            grouped[identity].changes.extend(event.changes)
    return list(grouped.values())


def _row_values_equal(old: Any, new: Any, *, schema_equivalent: bool = False) -> bool:
    if old == new:
        return True
    # ALTER COLUMN can make SQL Server return the same value using a different
    # Python type (for example int 10 -> nvarchar '10').  That is a schema
    # change, not automatically a row update.  Other values still compare
    # normally and are reported.
    return (
        schema_equivalent
        and old is not None
        and new is not None
        and type(old) is not type(new)
        and str(old) == str(new)
    )


def diff_snapshots(
    target: TableTarget,
    before: Snapshot,
    after: Snapshot,
    *,
    update_columns: Iterable[str] | None = None,
    equivalent_columns: Iterable[str] = (),
) -> list[ChangeEvent]:
    """Return grouped INSERT/UPDATE/DELETE events with changed columns only.

    ``update_columns`` is used when a schema change happens between polls.
    Inserts and deletes still contain the complete old/new row, while updates
    compare only the supplied common columns so added/dropped columns do not
    look like row updates.
    """
    if not target.primary_key:
        raise ValueError("A primary key is required for diffing.")
    timestamp = _now()
    events: list[ChangeEvent] = []
    before_keys, after_keys = set(before), set(after)
    update_column_set = set(update_columns) if update_columns is not None else None
    equivalent_column_set = set(equivalent_columns)

    for key in _ordered_keys(before_keys - after_keys):
        key_values = dict(zip(target.primary_key, key))
        for column in sorted(before[key]):
            events.append(_event(
                target, OP_DELETE, key_values, column,
                before[key][column], None, timestamp,
            ))
    for key in _ordered_keys(after_keys - before_keys):
        key_values = dict(zip(target.primary_key, key))
        for column in sorted(after[key]):
            events.append(_event(
                target, OP_INSERT, key_values, column,
                None, after[key][column], timestamp,
            ))
    for key in _ordered_keys(before_keys & after_keys):
        old_row, new_row = before[key], after[key]
        key_values = dict(zip(target.primary_key, key))
        columns = (
            update_column_set
            if update_column_set is not None
            else set(old_row) | set(new_row)
        )
        for column in sorted(columns):
            if update_column_set is not None and (
                column not in old_row or column not in new_row
            ):
                continue
            old_value, new_value = old_row.get(column), new_row.get(column)
            if not _row_values_equal(
                old_value,
                new_value,
                schema_equivalent=column in equivalent_column_set,
            ):
                events.append(_event(
                    target, OP_UPDATE, key_values, column,
                    old_value, new_value, timestamp,
                ))
    return _group_events(events)


class SnapshotPoller:
    """Poll configured tables and turn snapshot differences into events."""

    def __init__(
        self,
        connection_factory: Callable[[], Any] | None = None,
        *,
        config: Any = None,
        database: str | None = None,
        schema: Any = None,
        rowversion_tables: Iterable[str] | None = None,
        max_rows_per_table: int = 500,
    ) -> None:
        self.connection_factory = connection_factory
        self.config = config
        self.database = database or getattr(config, "database", None)
        self.schema = schema
        if isinstance(rowversion_tables, str):
            rowversion_tables = [rowversion_tables]
        self.rowversion_tables = (
            set(rowversion_tables) if rowversion_tables is not None else None
        )
        self.max_rows_per_table = int(max_rows_per_table)
        if not 1 <= self.max_rows_per_table <= 10000:
            raise ValueError("max_rows_per_table must be between 1 and 10000.")
        self._targets: list[TableTarget] | None = None
        self._snapshots: dict[tuple[str, str], Snapshot] | None = None
        self._poll_lock = threading.Lock()
        self.warnings: list[str] = []

    def _connect(self) -> Any:
        if self.connection_factory is not None:
            return self.connection_factory()
        if self.config is None:
            raise RuntimeError("A SQL Server connection factory or config is required.")
        import pyodbc
        from database.connection import connection_string

        self.config.validate()
        return pyodbc.connect(
            connection_string(self.config, self.database), autocommit=True, timeout=8
        )

    def _candidates(self, connection: Any) -> list[tuple[str, str, tuple[str, ...], int | None]]:
        if self.schema is not None:
            return [
                (
                    table.schema,
                    table.name,
                    tuple(table.primary_key),
                    table.approximate_row_count,
                )
                for table in getattr(self.schema, "tables", [])
            ]
        rows = connection.cursor().execute(
            """
            SELECT s.name, t.name
            FROM sys.tables t
            JOIN sys.schemas s ON s.schema_id=t.schema_id
            WHERE t.is_ms_shipped=0
            ORDER BY s.name, t.name
            """
        ).fetchall()
        return [(row[0], row[1], (), None) for row in rows]

    def _discover_targets(self, connection: Any) -> list[TableTarget]:
        candidates = self._candidates(connection)
        if self.rowversion_tables is not None:
            allowed = self.rowversion_tables
            candidates = [
                item for item in candidates
                if item[1] in allowed or f"{item[0]}.{item[1]}" in allowed
            ]
        targets: list[TableTarget] = []
        for schema, table, primary_key, approximate_rows in candidates:
            if approximate_rows is not None and int(approximate_rows) > self.max_rows_per_table:
                self.warnings.append(
                    f"Skipped {schema}.{table}: approximate row count exceeds "
                    f"the {self.max_rows_per_table}-row safety limit."
                )
                continue
            target = TableTarget(
                schema, table, primary_key, max_rows=self.max_rows_per_table
            )
            if not target.primary_key:
                target.primary_key = discover_primary_key(connection, target)
            if not target.primary_key:
                self.warnings.append(f"Skipped {schema}.{table}: no primary key.")
                continue
            targets.append(target)
        if not targets:
            raise ValueError("No tables with a primary key are available for polling.")
        return targets

    def _capture_all(self) -> tuple[dict[tuple[str, str], Snapshot], set[tuple[str, str]]]:
        connection = self._connect()
        try:
            if self._targets is None:
                self._targets = self._discover_targets(connection)
            current: dict[tuple[str, str], Snapshot] = {}
            skipped: set[tuple[str, str]] = set()
            for target in self._targets:
                try:
                    current[target.key] = read_snapshot(connection, target)
                except SnapshotLimitError as exc:
                    skipped.add(target.key)
                    self.warnings.append(str(exc))
            return current, skipped
        finally:
            connection.close()

    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        # ``since`` is retained for the common strategy interface. Snapshot
        # polling always compares the previous completed snapshot.
        del since
        with self._poll_lock:
            self.warnings = []
            current, _skipped = self._capture_all()
            if self._snapshots is None:
                self._snapshots = current
                return []
            events: list[ChangeEvent] = []
            for target in self._targets or []:
                if target.key not in current:
                    # A skipped/new target gets a fresh baseline next time;
                    # changes during the skipped interval are not fabricated.
                    continue
                before = self._snapshots.get(target.key)
                if before is None:
                    continue
                events.extend(diff_snapshots(target, before, current[target.key]))
            self._snapshots = current
            return events

    def reset(self) -> None:
        with self._poll_lock:
            self._snapshots = None
            self._targets = None
            self.warnings = []
