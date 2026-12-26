from __future__ import annotations

import json
import os
from datetime import date, datetime
from decimal import Decimal
from threading import RLock
from typing import Any

from flask import Flask, jsonify, render_template, request, send_file
from io import BytesIO

app = Flask(__name__)
app.config.update(JSON_SORT_KEYS=False, MAX_CONTENT_LENGTH=2 * 1024 * 1024)
_lock = RLock()
_connection: dict[str, Any] | None = None
_activity: list[dict[str, Any]] = []


def _activity_key_value(item: dict[str, Any]) -> dict[str, Any] | None:
    """Return the structured PK used to identify the latest change of a field."""
    value = item.get("keyValue")
    return value if isinstance(value, dict) else None


def _activity_identity(item: dict[str, Any]) -> tuple[str, str, str, str, str]:
    """Identify a cell, not just a field name, so equal field names in other rows stay separate."""
    key_value = _activity_key_value(item)
    key_token = (
        json.dumps(key_value, sort_keys=True, ensure_ascii=False, default=str)
        if key_value is not None
        else str(item.get("key", ""))
    )
    return (
        str(item.get("database", "")),
        str(item.get("schema", "dbo")),
        str(item.get("table", "")),
        key_token,
        str(item.get("field", "")),
    )


def record_activity(item: dict[str, Any]) -> None:
    """Keep only the newest value for each database/table/record/field.

    This is deliberately an in-memory display/report history.  It never issues
    SQL and therefore cannot delete or roll back a value in SQL Server.
    """
    identity = _activity_identity(item)
    with _lock:
        _activity[:] = [old for old in _activity if _activity_identity(old) != identity]
        _activity.append(item)


def activity_items(
    database: str | None = None, schema: str | None = None, table: str | None = None
) -> list[dict[str, Any]]:
    """Return a snapshot, optionally limited to one table."""
    with _lock:
        items = [dict(item) for item in _activity]
    return [
        item for item in items
        if (database is None or item.get("database") == database)
        and (schema is None or item.get("schema") == schema)
        and (table is None or item.get("table") == table)
    ]


def public_activity(item: dict[str, Any]) -> dict[str, Any]:
    """Do not expose the internal structured key just to render the history table."""
    result = dict(item)
    result.pop("keyValue", None)
    return result


def activity_text(value: Any) -> str:
    if value is None:
        return "NULL"
    return str(value)


def json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return f"<binary: {len(value)} bytes>"
    return value


def quote_identifier(value: str) -> str:
    """Safely quote SQL Server identifiers. Values are always query parameters."""
    return "[" + value.replace("]", "]]" ) + "]"


def odbc_escape(value: Any) -> str:
    return "{" + str(value).replace("}", "}}") + "}"


def connection_string(config: dict[str, Any], database: str | None = None) -> str:
    driver = config.get("driver", "ODBC Driver 18 for SQL Server")
    server = config["server"].strip()
    if config.get("instance"):
        server = f"{server}\\{config['instance'].strip()}"
    elif config.get("port"):
        server = f"{server},{int(config['port'])}"
    encrypt = "yes" if config.get("encrypt", True) else "no"
    parts = [f"DRIVER={odbc_escape(driver)}", f"SERVER={odbc_escape(server)}", f"DATABASE={odbc_escape(database or 'master')}", f"Encrypt={encrypt}", "TrustServerCertificate=yes", "Connection Timeout=8"]
    if config.get("auth", "sql") == "windows":
        parts.append("Trusted_Connection=yes")
    else:
        parts.extend([f"UID={odbc_escape(config['username'])}", f"PWD={odbc_escape(config['password'])}"])
    return ";".join(parts) + ";"


def get_connection(database: str | None = None):
    with _lock:
        if not _connection:
            raise RuntimeError("ابتدا مشخصات SQL Server را وارد و اتصال را آزمایش کنید.")
        config = dict(_connection)
    try:
        import pyodbc
    except ImportError as exc:
        raise RuntimeError("ماژول pyodbc یا کتابخانهٔ ODBC سیستم نصب نیست. راهنمای نصب ODBC را در README ببینید.") from exc
    return pyodbc.connect(connection_string(config, database), autocommit=False)


def ensure_db_name(name: str) -> str:
    if not isinstance(name, str) or not name or len(name) > 128 or "\x00" in name:
        raise ValueError("نام دیتابیس نامعتبر است.")
    return name


def get_table_metadata(conn, database: str, schema: str, table: str):
    cur = conn.cursor()
    cur.execute("""SELECT c.name, ty.name, c.max_length, c.precision, c.scale,
                          c.is_nullable, c.is_identity, c.is_computed,
                          CASE WHEN pk.column_id IS NULL THEN 0 ELSE 1 END AS is_primary_key
                   FROM sys.tables t
                   JOIN sys.schemas s ON t.schema_id=s.schema_id
                   JOIN sys.columns c ON t.object_id=c.object_id
                   JOIN sys.types ty ON c.user_type_id=ty.user_type_id
                   LEFT JOIN (SELECT ic.object_id, ic.column_id FROM sys.indexes i
                              JOIN sys.index_columns ic ON i.object_id=ic.object_id AND i.index_id=ic.index_id
                              WHERE i.is_primary_key=1) pk ON c.object_id=pk.object_id AND c.column_id=pk.column_id
                   WHERE s.name=? AND t.name=? ORDER BY c.column_id""", schema, table)
    rows = cur.fetchall()
    if not rows:
        raise ValueError("جدول پیدا نشد یا دسترسی مشاهدهٔ ساختار ندارید.")
    cols = []
    for row in rows:
        cols.append({"name": row[0], "type": row[1], "maxLength": row[2], "precision": row[3], "scale": row[4],
                     "nullable": bool(row[5]), "identity": bool(row[6]), "computed": bool(row[7]), "primaryKey": bool(row[8])})
    return cols


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/api/connect")
def connect():
    global _connection
    data = request.get_json(silent=True) or {}
    auth = data.get("auth", "sql")
    server = str(data.get("server", "")).strip()
    if not server:
        return jsonify(error="نام سرور را وارد کنید."), 400
    if data.get("instance") and data.get("port"):
        return jsonify(error="پورت و Instance را هم‌زمان وارد نکنید."), 400
    config = {"server": server, "instance": str(data.get("instance", "")).strip(), "port": str(data.get("port", "")).strip(),
              "auth": auth, "driver": data.get("driver", "ODBC Driver 17 for SQL Server"), "encrypt": not bool(data.get("legacy2008", False))}
    if auth == "sql":
        config["username"] = str(data.get("username", "")).strip()
        config["password"] = str(data.get("password", ""))
        if not config["username"] or not config["password"]:
            return jsonify(error="نام کاربری و رمز SQL را وارد کنید."), 400
    with _lock:
        _connection = config
    try:
        with get_connection("master") as conn:
            row = conn.cursor().execute("SELECT CAST(SERVERPROPERTY('ServerName') AS nvarchar(128)), CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(30))").fetchone()
            dbs = conn.cursor().execute("SELECT name FROM sys.databases WHERE state_desc='ONLINE' ORDER BY name").fetchall()
        return jsonify(connected=True, serverName=row[0], version=row[1], databases=[r[0] for r in dbs])
    except Exception as exc:
        with _lock:
            _connection = None
        return jsonify(connected=False, error=f"اتصال برقرار نشد: {exc}"), 503


@app.get("/api/databases")
def databases():
    try:
        with get_connection("master") as conn:
            rows = conn.cursor().execute("SELECT name FROM sys.databases WHERE state_desc='ONLINE' ORDER BY name").fetchall()
        return jsonify(databases=[r[0] for r in rows])
    except Exception as exc:
        return jsonify(error=str(exc)), 503


@app.get("/api/tables")
def tables():
    database = ensure_db_name(request.args.get("database", ""))
    try:
        with get_connection(database) as conn:
            rows = conn.cursor().execute("""SELECT s.name, t.name, SUM(p.rows) AS row_count
                     FROM sys.tables t JOIN sys.schemas s ON t.schema_id=s.schema_id
                     LEFT JOIN sys.partitions p ON p.object_id=t.object_id AND p.index_id IN (0,1)
                     GROUP BY s.name,t.name ORDER BY s.name,t.name""").fetchall()
        return jsonify(tables=[{"schema": r[0], "name": r[1], "rowCount": int(r[2] or 0)} for r in rows])
    except Exception as exc:
        return jsonify(error=str(exc)), 503


@app.get("/api/columns")
def columns():
    database = ensure_db_name(request.args.get("database", ""))
    schema, table = request.args.get("schema", "dbo"), request.args.get("table", "")
    try:
        with get_connection(database) as conn:
            data = get_table_metadata(conn, database, schema, table)
        return jsonify(columns=data)
    except Exception as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/rows")
def rows():
    database = ensure_db_name(request.args.get("database", ""))
    schema, table = request.args.get("schema", "dbo"), request.args.get("table", "")
    changed_only = request.args.get("changedOnly", "").lower() in {"1", "true", "yes"}
    try:
        page = max(1, int(request.args.get("page", 1)))
        page_size = min(200, max(1, int(request.args.get("pageSize", 50))))
        with get_connection(database) as conn:
            cols = get_table_metadata(conn, database, schema, table)
            names = [c["name"] for c in cols]
            pk = [c["name"] for c in cols if c["primaryKey"]]
            if not names:
                return jsonify(rows=[], columns=[], primaryKey=pk, total=0, page=page,
                               pageSize=page_size, changedOnly=changed_only, changedColumns=[])

            qtable = f"{quote_identifier(schema)}.{quote_identifier(table)}"
            changed_columns: list[str] = []
            record_keys: list[dict[str, Any]] = []
            if changed_only:
                # The activity store contains only the latest value for each cell.
                # Use its structured PK to return just the records that have changes.
                activity = activity_items(database, schema, table)
                changed_columns = list(dict.fromkeys(str(item.get("field", "")) for item in activity))
                col_names = set(names)
                changed_columns = [name for name in changed_columns if name in col_names]
                seen_keys = set()
                for item in activity:
                    key_value = _activity_key_value(item)
                    if not key_value or set(key_value) != set(pk):
                        continue
                    token = json.dumps(key_value, sort_keys=True, ensure_ascii=False, default=str)
                    if token in seen_keys:
                        continue
                    seen_keys.add(token)
                    record_keys.append({k: key_value[k] for k in pk})

                if not changed_columns or not record_keys:
                    return jsonify(rows=[], columns=[], primaryKey=pk, total=0, page=page,
                                   pageSize=page_size, changedOnly=True,
                                   changedColumns=changed_columns)

                # Keep PKs visible for context and for safe editing; hide every
                # other column which has not changed in the display history.
                cols = [c for c in cols if c["primaryKey"] or c["name"] in changed_columns]
                names = [c["name"] for c in cols]
                conditions = []
                params: list[Any] = []
                for key_value in record_keys:
                    conditions.append(
                        "(" + " AND ".join(f"{quote_identifier(k)}=?" for k in pk) + ")"
                    )
                    params.extend(key_value[k] for k in pk)
                where = " WHERE " + " OR ".join(conditions)
                total = conn.cursor().execute(
                    f"SELECT COUNT_BIG(*) FROM {qtable}{where}", tuple(params)
                ).fetchone()[0]
                order = ", ".join(quote_identifier(x) for x in pk)
                select = ", ".join(quote_identifier(x) for x in names)
                result = conn.cursor().execute(
                    f"SELECT {select} FROM {qtable}{where} ORDER BY {order} "
                    "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                    tuple(params) + ((page - 1) * page_size, page_size),
                ).fetchall()
            else:
                total = conn.cursor().execute(f"SELECT COUNT_BIG(*) FROM {qtable}").fetchone()[0]
                order = ", ".join(quote_identifier(x) for x in pk) if pk else "(SELECT NULL)"
                select = ", ".join(quote_identifier(x) for x in names)
                result = conn.cursor().execute(
                    f"SELECT {select} FROM {qtable} ORDER BY {order} "
                    "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
                    ((page - 1) * page_size, page_size),
                ).fetchall()

            records = []
            for record in result:
                item = {name: json_value(value) for name, value in zip(names, record)}
                item["__key"] = (
                    {k: json_value(record[names.index(k)]) for k in pk} if pk else None
                )
                records.append(item)
        return jsonify(
            rows=records, columns=cols, primaryKey=pk, total=int(total), page=page,
            pageSize=page_size, changedOnly=changed_only, changedColumns=changed_columns,
        )
    except Exception as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/update")
def update():
    data = request.get_json(silent=True) or {}
    description = str(data.get("description", "")).strip()
    database, schema, table, field = data.get("database", ""), data.get("schema", "dbo"), data.get("table", ""), data.get("field", "")
    key = data.get("key")
    if not description: return jsonify(error="شرح تغییر را وارد کنید."), 400
    if not isinstance(key, dict) or not key: return jsonify(error="ویرایش امن نیازمند کلید اصلی جدول است."), 400
    try:
        database = ensure_db_name(database)
        with get_connection(database) as conn:
            cols = get_table_metadata(conn, database, schema, table)
            col_names = {c["name"] for c in cols}
            if field not in col_names: raise ValueError("ستون انتخاب‌شده متعلق به این جدول نیست.")
            meta = next(c for c in cols if c["name"] == field)
            if meta["identity"] or meta["computed"] or meta["type"] in ("timestamp", "rowversion"):
                raise ValueError("این فیلد سیستمی/محاسباتی است و قابل ویرایش نیست.")
            pk_names = [c["name"] for c in cols if c["primaryKey"]]
            if set(key) != set(pk_names): raise ValueError("کلید رکورد معتبر نیست.")
            qtable = f"{quote_identifier(schema)}.{quote_identifier(table)}"
            where = " AND ".join(f"{quote_identifier(k)}=?" for k in pk_names)
            cur = conn.cursor()
            old = cur.execute(f"SELECT {quote_identifier(field)} FROM {qtable} WHERE {where}", tuple(key[k] for k in pk_names)).fetchone()
            if old is None: raise ValueError("رکورد پیدا نشد؛ ممکن است هم‌زمان تغییر کرده باشد.")
            previous = json_value(old[0]); new_value = data.get("value")
            if new_value is not None and not isinstance(new_value, (str, int, float, bool)):
                raise ValueError("مقدار جدید نامعتبر است.")
            cur.execute(f"UPDATE {qtable} SET {quote_identifier(field)}=? WHERE {where}", (new_value, *(key[k] for k in pk_names)))
            if cur.rowcount != 1: raise ValueError("تعداد رکوردهای به‌روزشده یک نبود؛ تغییر لغو شد.")
            conn.commit()
        key_display = ", ".join(f"{k}={activity_text(key[k])}" for k in pk_names)
        record_activity({
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "database": database,
            "schema": schema,
            "table": table,
            "field": field,
            "key": str(key),
            "keyDisplay": key_display,
            "keyValue": {k: json_value(key[k]) for k in pk_names},
            "old": json_value(previous),
            "new": json_value(new_value),
            "description": description,
        })
        return jsonify(saved=True, oldValue=previous, newValue=new_value)
    except Exception as exc:
        return jsonify(error=str(exc)), 400


@app.get("/api/activity")
def activity():
    """Read-only in-memory history used by the changed-columns view."""
    try:
        database = request.args.get("database")
        if database is not None:
            ensure_db_name(database)
        items = activity_items(
            database=database,
            schema=request.args.get("schema"),
            table=request.args.get("table"),
        )
        return jsonify(activities=[public_activity(item) for item in items], count=len(items))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400


@app.post("/api/activity/clear")
def clear_activity():
    """Clear only the program's display/report history, never SQL Server data."""
    with _lock:
        count = len(_activity)
        _activity.clear()
    return jsonify(cleared=True, count=count, databaseChanged=False)


@app.get("/api/report.md")
def report():
    items = activity_items()
    lines = [
        "# گزارش تغییرات دیتابیس SQL Server",
        "",
        f"ساخته‌شده: {datetime.now().astimezone().isoformat(timespec='minutes')}",
        "",
        "> فقط آخرین تغییر هر فیلد نمایش داده می‌شود؛ پاک کردن تاریخچه تأثیری بر داده‌های دیتابیس ندارد.",
        "",
        "| زمان | دیتابیس | جدول | فیلد | کلید رکورد | مقدار قبلی | مقدار جدید | شرح کار |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for item in items:
        table_name = f"{item.get('schema', 'dbo')}.{item.get('table', '')}"
        values = [
            item.get("time", ""), item.get("database", ""), table_name,
            item.get("field", ""), item.get("keyDisplay") or item.get("key", ""),
            item.get("old"), item.get("new"), item.get("description", ""),
        ]
        cells = [activity_text(value).replace("|", "\\|").replace("\n", " ") for value in values]
        lines.append("| " + " | ".join(cells) + " |")
    if not items:
        lines += ["", "هنوز تغییری از طریق این برنامه ثبت نشده است."]
    return send_file(
        BytesIO(("\n".join(lines) + "\n").encode("utf-8")),
        mimetype="text/markdown; charset=utf-8", as_attachment=True,
        download_name="sql-change-report.md",
    )


if __name__ == "__main__":
    app.run(host=os.environ.get("APP_HOST", "127.0.0.1"), port=int(os.environ.get("APP_PORT", "5000")), debug=False)
