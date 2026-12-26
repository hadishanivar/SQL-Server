"""Read-only, whole-database schema and row snapshot polling.

The first successful poll is a baseline. Later polls compare the complete
current schema and table contents with the previous completed snapshot.  Only
SELECT statements are issued.  Keyed tables are read in pages so large tables
are not silently truncated; tables without a primary key are read in full and
reported as delete+insert differences because row identity is not available.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Callable, Iterable

from monitoring.event_reader import (
    OP_ADD_COLUMN,
    OP_ALTER_COLUMN,
    OP_CREATE_TABLE,
    OP_DELETE,
    OP_DROP_COLUMN,
    OP_DROP_TABLE,
    OP_INSERT,
    SOURCE_POLL,
    ChangeEvent,
    ColumnChange,
)
from monitoring.polling import TableTarget, diff_snapshots, quote_identifier

ROW_NUMBER_ALIAS = "__holloo_monitor_row_number__"
TABLE_SCHEMA_COLUMN = "__table__"

SCHEMA_QUERY = """
    SELECT s.name AS SchemaName, t.name AS TableName, c.name AS ColumnName,
           ty.name AS DataType, c.max_length AS MaxLength,
           c.precision AS Precision, c.scale AS Scale,
           c.is_nullable AS IsNullable, c.is_identity AS IsIdentity,
           c.is_computed AS IsComputed, pk.key_ordinal AS PrimaryKeyOrdinal
    FROM sys.tables t
    JOIN sys.schemas s ON s.schema_id=t.schema_id
    LEFT JOIN sys.columns c ON c.object_id=t.object_id
    LEFT JOIN sys.types ty ON ty.user_type_id=c.user_type_id
    LEFT JOIN (
        SELECT ic.object_id, ic.column_id, ic.key_ordinal
        FROM sys.indexes i
        JOIN sys.index_columns ic
          ON ic.object_id=i.object_id AND ic.index_id=i.index_id
        WHERE i.is_primary_key=1
    ) pk ON pk.object_id=c.object_id AND pk.column_id=c.column_id
    WHERE t.is_ms_shipped=0
    ORDER BY s.name, t.name, c.column_id
"""


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    data_type: str
    max_length: int = 0
    precision: int = 0
    scale: int = 0
    nullable: bool = True
    identity: bool = False
    computed: bool = False
    primary_key: bool = False
    key_ordinal: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TableSchema:
    schema: str
    name: str
    columns: tuple[ColumnSchema, ...] = ()

    @property
    def key(self) -> tuple[str, str]:
        return self.schema, self.name

    @property
    def primary_key(self) -> tuple[str, ...]:
        # sorted() is stable, so fake/metadata rows with no key ordinal retain
        # their original column order.
        return tuple(
            column.name
            for column in sorted(
                (column for column in self.columns if column.primary_key),
                key=lambda column: column.key_ordinal,
            )
        )

    def column_map(self) -> dict[str, ColumnSchema]:
        return {column.name: column for column in self.columns}


@dataclass
class TableSnapshot:
    primary_key: tuple[str, ...]
    rows: dict[tuple[Any, ...], dict[str, Any]] | list[dict[str, Any]]


SchemaSnapshot = dict[tuple[str, str], TableSchema]


def _integer(value: Any) -> int:
    return int(value or 0)


def _row_dict(cursor: Any, row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)
    names = [description[0] for description in cursor.description]
    return dict(zip(names, row))


def read_schema(connection: Any) -> SchemaSnapshot:
    """Read tables, columns, types and primary-key order using metadata only."""
    cursor = connection.cursor()
    cursor.execute(SCHEMA_QUERY)
    builders: dict[tuple[str, str], dict[str, ColumnSchema]] = {}
    for row in cursor.fetchall():
        item = _row_dict(cursor, row)
        schema_name = item.get("SchemaName")
        table_name = item.get("TableName")
        column_name = item.get("ColumnName")
        if not schema_name or not table_name:
            continue
        key = (str(schema_name), str(table_name))
        columns = builders.setdefault(key, {})
        if column_name is None:
            continue
        columns[str(column_name)] = ColumnSchema(
            name=str(column_name),
            data_type=str(item.get("DataType") or ""),
            max_length=_integer(item.get("MaxLength")),
            precision=_integer(item.get("Precision")),
            scale=_integer(item.get("Scale")),
            nullable=bool(item.get("IsNullable")),
            identity=bool(item.get("IsIdentity")),
            computed=bool(item.get("IsComputed")),
            primary_key=item.get("PrimaryKeyOrdinal") is not None,
            key_ordinal=_integer(item.get("PrimaryKeyOrdinal")),
        )
    return {
        key: TableSchema(key[0], key[1], tuple(columns.values()))
        for key, columns in builders.items()
    }


def _table_row(
    row: Any, column_names: list[str], *, offset: int = 0
) -> dict[str, Any]:
    """Map a result row by the metadata column order, not by alias names.

    SQL Server identifiers are case-insensitive in many collations, and a
    table can legally contain a column with the same name as our row-number
    alias.  Positional mapping for normal pyodbc rows avoids both problems.
    """
    if isinstance(row, dict):
        raw = dict(row)
        if all(name in raw for name in column_names):
            return {name: raw[name] for name in column_names}
        values: dict[str, list[Any]] = defaultdict(list)
        for key, value in raw.items():
            values[str(key).casefold()].append(value)
        missing = [name for name in column_names if name.casefold() not in values]
        if missing:
            raise ValueError(f"Columns not returned: {', '.join(missing)}")
        if any(len(values[name.casefold()]) != 1 for name in column_names):
            raise ValueError("Ambiguous case-insensitive column names in result row.")
        return {name: values[name.casefold()][0] for name in column_names}
    values = tuple(row)
    required = offset + len(column_names)
    if len(values) < required:
        raise ValueError("SQL Server returned fewer columns than the table schema.")
    return {
        name: values[offset + index]
        for index, name in enumerate(column_names)
    }


def read_table_snapshot(
    connection: Any, table: TableSchema, page_size: int = 500
) -> TableSnapshot:
    """Read every row of one table, paging keyed tables for SQL Server 2008."""
    if not 1 <= int(page_size) <= 10000:
        raise ValueError("page_size must be between 1 and 10000.")
    page_size = int(page_size)
    qualified_name = f"{quote_identifier(table.schema)}.{quote_identifier(table.name)}"
    primary_key = table.primary_key
    column_names = [column.name for column in table.columns]
    if not column_names:
        raise ValueError(f"Table {table.schema}.{table.name} has no readable columns.")
    select_columns = ", ".join(quote_identifier(column) for column in column_names)

    if not primary_key:
        # Without a key there is no deterministic keyset pagination.  A full
        # read is intentional: silently truncating this table would violate
        # the whole-database requirement.
        cursor = connection.cursor()
        cursor.execute(f"SELECT {select_columns} FROM {qualified_name}")
        rows = [
            _table_row(row, column_names)
            for row in cursor.fetchall()
        ]
        return TableSnapshot(primary_key=(), rows=rows)

    order = ", ".join(quote_identifier(column) for column in primary_key)
    # Keep the internal alias distinct from every user column, including
    # case-only collisions allowed by SQL Server collations.
    used_names = {name.casefold() for name in column_names}
    row_number_alias = ROW_NUMBER_ALIAS
    while row_number_alias.casefold() in used_names:
        row_number_alias += "_"
    quoted_alias = quote_identifier(row_number_alias)
    query = (
        "SELECT * FROM ("
        f"SELECT ROW_NUMBER() OVER (ORDER BY {order}) AS {quoted_alias}, "
        f"{select_columns} FROM {qualified_name}"
        ") AS __holloo_monitor_paged "
        f"WHERE {quoted_alias} > ? AND {quoted_alias} <= ? "
        f"ORDER BY {quoted_alias}"
    )
    result: dict[tuple[Any, ...], dict[str, Any]] = {}
    offset = 0
    while True:
        cursor = connection.cursor()
        cursor.execute(query, offset, offset + page_size)
        raw_rows = cursor.fetchall()
        for row in raw_rows:
            # The first result column is our internal row number; the remaining
            # columns follow the metadata order used in SELECT above.
            values = _table_row(row, column_names, offset=1)
            missing = [column for column in primary_key if column not in values]
            if missing:
                raise ValueError(
                    f"Primary key columns not returned: {', '.join(missing)}"
                )
            if any(values[column] is None for column in primary_key):
                raise ValueError("Primary key columns cannot contain NULL.")
            key = tuple(values[column] for column in primary_key)
            try:
                hash(key)
            except TypeError:
                key = tuple(repr(value) for value in key)
            if key in result:
                raise ValueError("Duplicate primary key values in snapshot.")
            result[key] = values
        if len(raw_rows) < page_size:
            break
        offset += len(raw_rows)
    return TableSnapshot(primary_key=primary_key, rows=result)


def _schema_event(
    table: TableSchema,
    operation: str,
    *,
    column: str = TABLE_SCHEMA_COLUMN,
    old: Any = None,
    new: Any = None,
) -> ChangeEvent:
    return ChangeEvent(
        table=table.name,
        schema=table.schema,
        operation=operation,
        changes=[ColumnChange(column=column, old=old, new=new)],
        source=SOURCE_POLL,
    )


def diff_schema(before: SchemaSnapshot, after: SchemaSnapshot) -> list[ChangeEvent]:
    """Return table/column additions, removals and definition changes."""
    events: list[ChangeEvent] = []
    before_keys, after_keys = set(before), set(after)

    for key in sorted(before_keys - after_keys):
        table = before[key]
        events.append(_schema_event(table, OP_DROP_TABLE, old=table.name))
    for key in sorted(after_keys - before_keys):
        table = after[key]
        events.append(_schema_event(table, OP_CREATE_TABLE, new=table.name))

    for key in sorted(before_keys & after_keys):
        old_table, new_table = before[key], after[key]
        old_columns = old_table.column_map()
        new_columns = new_table.column_map()
        for name in sorted(set(old_columns) - set(new_columns)):
            events.append(_schema_event(
                new_table, OP_DROP_COLUMN, column=name,
                old=old_columns[name].to_dict(),
            ))
        for name in sorted(set(new_columns) - set(old_columns)):
            events.append(_schema_event(
                new_table, OP_ADD_COLUMN, column=name,
                new=new_columns[name].to_dict(),
            ))
        for name in sorted(set(old_columns) & set(new_columns)):
            old_column, new_column = old_columns[name], new_columns[name]
            if old_column != new_column:
                events.append(_schema_event(
                    new_table, OP_ALTER_COLUMN, column=name,
                    old=old_column.to_dict(), new=new_column.to_dict(),
                ))
    return events


def _row_signature(row: dict[str, Any]) -> str:
    return json.dumps(
        row, sort_keys=True, ensure_ascii=False, default=str,
        separators=(",", ":"),
    )


def _unkeyed_event(
    table: TableSchema,
    operation: str,
    row: dict[str, Any],
    identity: dict[str, Any],
    timestamp: str,
) -> ChangeEvent:
    changes = []
    for column in sorted(row):
        changes.append(ColumnChange(
            column=column,
            old=row[column] if operation == OP_DELETE else None,
            new=row[column] if operation == OP_INSERT else None,
        ))
    return ChangeEvent(
        table=table.name,
        schema=table.schema,
        operation=operation,
        pk_values=identity,
        changes=changes,
        source=SOURCE_POLL,
        detected_at=timestamp,
    )


def diff_unkeyed_snapshots(
    table: TableSchema,
    before_rows: list[dict[str, Any]],
    after_rows: list[dict[str, Any]],
    *,
    compare_columns: Iterable[str] | None = None,
    equivalent_columns: Iterable[str] = (),
) -> list[ChangeEvent]:
    """Diff row contents when no primary key exists.

    An UPDATE is necessarily represented as DELETE+INSERT because there is no
    stable row identity.  Synthetic hashes are display keys only; they are not
    SQL Server keys and are never used in a write statement.

    When ``compare_columns`` is supplied (because the schema changed between
    polls), only those columns participate in row matching.  Events still use
    the complete original rows, and altered columns are normalized only for
    comparison so a type conversion alone does not create a false row change.
    """
    timestamp = datetime.now().astimezone().isoformat(timespec="milliseconds")
    compared_columns = set(compare_columns) if compare_columns is not None else None
    equivalent_column_set = set(equivalent_columns)

    def comparison_row(row: dict[str, Any]) -> dict[str, Any]:
        if compared_columns is None:
            return row
        result = {}
        for column in sorted(compared_columns):
            if column not in row:
                continue
            value = row[column]
            if column in equivalent_column_set and value is not None:
                # Both sides use the same tagged representation for altered
                # columns; int 10 and nvarchar '10' therefore compare equal.
                value = {"__holloo_schema_value__": str(value)}
            result[column] = value
        return result

    def grouped(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            result[_row_signature(comparison_row(row))].append(row)
        return result

    before_groups = grouped(before_rows)
    after_groups = grouped(after_rows)
    events: list[ChangeEvent] = []

    for signature in sorted(set(before_groups) | set(after_groups)):
        old_group = before_groups.get(signature, [])
        new_group = after_groups.get(signature, [])
        removed = max(0, len(old_group) - len(new_group))
        added = max(0, len(new_group) - len(old_group))
        digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()
        # Groups normally contain identical comparison rows.  Slicing keeps
        # duplicate occurrences visible instead of collapsing them in a dict.
        removed_rows = old_group[len(new_group):] if removed else []
        added_rows = new_group[len(old_group):] if added else []
        for index, row in enumerate(removed_rows):
            identity = {
                "__monitor_row_hash__": digest,
                "__monitor_occurrence__": index + 1,
            }
            events.append(_unkeyed_event(table, OP_DELETE, row, identity, timestamp))
        for index, row in enumerate(added_rows):
            identity = {
                "__monitor_row_hash__": digest,
                "__monitor_occurrence__": index + 1,
            }
            events.append(_unkeyed_event(table, OP_INSERT, row, identity, timestamp))
    return events


def diff_table_snapshots(
    table: TableSchema,
    before: TableSnapshot,
    after: TableSnapshot,
    *,
    compare_columns: Iterable[str] | None = None,
    equivalent_columns: Iterable[str] = (),
) -> list[ChangeEvent]:
    if before.primary_key != after.primary_key:
        raise ValueError("Primary key changed; establish a fresh row baseline.")
    if before.primary_key:
        if not isinstance(before.rows, dict) or not isinstance(after.rows, dict):
            raise TypeError("Keyed snapshots must contain row dictionaries.")
        target = TableTarget(table.schema, table.name, before.primary_key)
        return diff_snapshots(
            target,
            before.rows,
            after.rows,
            update_columns=compare_columns,
            equivalent_columns=equivalent_columns,
        )
    if isinstance(before.rows, dict) or isinstance(after.rows, dict):
        raise TypeError("Unkeyed snapshots must contain row lists.")
    return diff_unkeyed_snapshots(
        table,
        before.rows,
        after.rows,
        compare_columns=compare_columns,
        equivalent_columns=equivalent_columns,
    )


class FullDatabasePoller:
    """Poll the complete selected database and emit row/schema differences."""

    def __init__(
        self,
        connection_factory: Callable[[], Any] | None = None,
        *,
        config: Any = None,
        database: str | None = None,
        page_size: int = 500,
    ) -> None:
        self.connection_factory = connection_factory
        self.config = config
        self.database = database or getattr(config, "database", None)
        self.page_size = int(page_size)
        if not 1 <= self.page_size <= 10000:
            raise ValueError("page_size must be between 1 and 10000.")
        self._schema: SchemaSnapshot | None = None
        self._row_snapshots: dict[tuple[str, str], TableSnapshot] | None = None
        self._poll_lock = threading.Lock()
        self.warnings: list[str] = []

    def _connect(self) -> Any:
        if self.connection_factory is not None:
            return self.connection_factory()
        if self.config is None:
            raise RuntimeError("A SQL Server connection factory or config is required.")
        if not self.database or not str(self.database).strip():
            raise ValueError("Select a database before starting full-database polling.")
        import pyodbc
        from database.connection import connection_string

        self.config.validate()
        return pyodbc.connect(
            connection_string(self.config, self.database), autocommit=True, timeout=8
        )

    def _capture(self) -> tuple[SchemaSnapshot, dict[tuple[str, str], TableSnapshot]]:
        connection = self._connect()
        try:
            schema = read_schema(connection)
            rows = {
                key: read_table_snapshot(connection, table, self.page_size)
                for key, table in schema.items()
            }
            return schema, rows
        finally:
            connection.close()

    def _add_unkeyed_warnings(self, schema: SchemaSnapshot) -> None:
        for table in schema.values():
            if not table.primary_key:
                self.warnings.append(
                    f"{table.schema}.{table.name}: no primary key; row changes "
                    "are reported as DELETE+INSERT and row identity is ambiguous."
                )

    @property
    def schema_snapshot(self) -> SchemaSnapshot | None:
        return self._schema

    @property
    def row_snapshots(self) -> dict[tuple[str, str], TableSnapshot] | None:
        return self._row_snapshots

    def poll(self, since: datetime | None = None) -> list[ChangeEvent]:
        del since  # Snapshot polling always uses the previous completed snapshot.
        with self._poll_lock:
            self.warnings = []
            schema, rows = self._capture()
            if self._schema is None or self._row_snapshots is None:
                self._schema = schema
                self._row_snapshots = rows
                self._add_unkeyed_warnings(schema)
                return []

            events = diff_schema(self._schema, schema)
            for key in sorted(set(self._schema) & set(schema)):
                old_table = self._schema[key]
                new_table = schema[key]
                old_snapshot = self._row_snapshots[key]
                new_snapshot = rows[key]
                old_columns = old_table.column_map()
                new_columns = new_table.column_map()
                common_columns = sorted(set(old_columns) & set(new_columns))
                altered_columns = {
                    name for name in common_columns
                    if old_columns[name] != new_columns[name]
                }
                schema_changed = old_columns != new_columns
                compare_columns = common_columns if schema_changed else None

                if old_table.primary_key != new_table.primary_key:
                    # A changed key cannot be used to match old and new rows.
                    # Compare their contents instead, while still reporting the
                    # schema alteration separately.  This avoids both a crash
                    # and silently discarding row changes in this poll.
                    before_rows = (
                        list(old_snapshot.rows.values())
                        if isinstance(old_snapshot.rows, dict)
                        else old_snapshot.rows
                    )
                    after_rows = (
                        list(new_snapshot.rows.values())
                        if isinstance(new_snapshot.rows, dict)
                        else new_snapshot.rows
                    )
                    events.extend(diff_unkeyed_snapshots(
                        new_table,
                        before_rows,
                        after_rows,
                        compare_columns=compare_columns,
                        equivalent_columns=altered_columns,
                    ))
                    self.warnings.append(
                        f"{new_table.schema}.{new_table.name}: primary key changed; "
                        "row differences are compared by content."
                    )
                    continue

                # Added/dropped columns are represented by schema events.  For
                # updates, compare only common columns so those schema changes
                # do not become false row updates; genuine row changes in the
                # same poll are still emitted.
                events.extend(diff_table_snapshots(
                    new_table,
                    old_snapshot,
                    new_snapshot,
                    compare_columns=compare_columns,
                    equivalent_columns=altered_columns,
                ))
            self._schema = schema
            self._row_snapshots = rows
            self._add_unkeyed_warnings(schema)
            return events

    def reset(self) -> None:
        with self._poll_lock:
            self._schema = None
            self._row_snapshots = None
            self.warnings = []
