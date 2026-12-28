"""Holoo database layer for «دستیار هلو» — register products in dbo.ARTICLE.

Connection settings are identical to the main program (برنامه/app.py):
server / instance / port / Windows-or-SQL auth / ODBC driver / legacy-2008
encryption toggle.  Default database is Holoo1 on the local server «.» with
Windows authentication, exactly as in holoo-product-fields-db-map.md.

Safety rules (from that field test):
  * All values are sent as query parameters — never string-interpolated.
  * A_Code and A_Code_C are always written together.
  * Creation_Date / Endeditdate are set by SQL Server (GETDATE()).
  * Exist (stock) is left at 0 — stock only changes through warehouse docs.
  * Exist2 is computed — never inserted.
  * IncField is the program's internal counter — never invented here; it is
    only provided when the column is NOT NULL without a default, and then
    copied from the latest existing article (template row).
  * Writes run in a transaction and roll back on any error.
"""
from __future__ import annotations

from product_fields import apply_defaults

DEFAULT_DATABASE = "Holoo1"

# Columns written from the product dict, in INSERT orderbest.  Values come
# from product_fields keys; see build_article_row().
KNOWN_COLUMNS = [
    "A_Code", "A_Code_C", "A_Name",
    "Sel_Price", "FixedBuy_Price",
    "VahedCode", "Levy", "scot", "MinPrice", "MaxPrice", "A_Min", "A_Max",
    "Model", "A_Country", "Place", "Attribute", "Karton_Code", "Finish_Date",
    "Other1", "Other2", "Other3", "Other4", "Other5",
    "Other6", "Other7", "Other8", "Other9", "Other10",
    "TypeArt", "IsActive", "Exist",
]

# varchar(50) columns in the tested database — truncate instead of failing.
TRUNCATE_50 = ("Model", "Place", "Karton_Code")

_SAFE_DEFAULTS = {
    "IncField": 0, "TypeArt": 12, "IsActive": 1, "Exist": 0,
    "Levy": 10, "scot": 0, "Sel_Price": 0, "FixedBuy_Price": 0,
    "MinPrice": 0, "MaxPrice": 0, "A_Min": 0, "A_Max": 0, "VahedCode": 1,
}


def quote_identifier(value: str) -> str:
    return "[" + str(value).replace("]", "]]") + "]"


def _odbc_escape(value) -> str:
    return "{" + str(value).replace("}", "}}") + "}"


def connection_string(config: dict, database: str | None = None) -> str:
    driver = config.get("driver", "ODBC Driver 17 for SQL Server")
    server = str(config.get("server") or ".").strip()
    if config.get("instance"):
        server = f"{server}\\{str(config['instance']).strip()}"
    elif config.get("port"):
        server = f"{server},{int(config['port'])}"
    encrypt = "yes" if config.get("encrypt", True) else "no"
    dbname = database or config.get("database") or DEFAULT_DATABASE
    parts = [
        f"DRIVER={_odbc_escape(driver)}",
        f"SERVER={_odbc_escape(server)}",
        f"DATABASE={_odbc_escape(dbname)}",
        f"Encrypt={encrypt}",
        "TrustServerCertificate=yes",
        "Connection Timeout=8",
    ]
    if config.get("auth", "windows") == "windows":
        parts.append("Trusted_Connection=yes")
    else:
        parts.append(f"UID={_odbc_escape(config.get('username', ''))}")
        parts.append(f"PWD={_odbc_escape(config.get('password', ''))}")
    return ";".join(parts) + ";"


def get_connection(config: dict, database: str | None = None):
    try:
        import pyodbc
    except ImportError as exc:
        raise RuntimeError(
            "ماژول pyodbc یا درایور ODBC نصب نیست. راهنمای نصب در README برنامه است."
        ) from exc
    return pyodbc.connect(connection_string(config, database), autocommit=False)


def test_connection(config: dict) -> dict:
    with get_connection(config, "master") as conn:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT CAST(SERVERPROPERTY('ServerName') AS nvarchar(128)), "
            "CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(30))"
        ).fetchone()
        dbs = cur.execute(
            "SELECT name FROM sys.databases WHERE state_desc='ONLINE' ORDER BY name"
        ).fetchall()
    return {
        "connected": True,
        "serverName": row[0] if row else "",
        "version": row[1] if row else "",
        "databases": [r[0] for r in dbs],
    }


def list_units(config: dict) -> list[dict]:
    """dbo.UNIT — VahedCode in ARTICLE is a FK to Unit_Code (see field map §10)."""
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT Unit_Code, Unit_Name, Unit_Few FROM dbo.UNIT ORDER BY Unit_Code"
        ).fetchall()
    return [{"code": r[0], "name": r[1], "few": r[2]} for r in rows]


def resolve_unit(product: dict, units: list[dict] | None) -> dict:
    """Fill unit_code from a spoken unit_name (DB units first, عدد fallback).

    With no spoken unit the code stays None on purpose: the assistant asks
    for the unit explicitly instead of silently assuming «عدد».  (The last
    -resort default lives only in build_article_row for direct callers.)
    """
    out = dict(product)
    if out.get("unit_code") is not None:
        return out
    name = out.get("unit_name")
    if not name:
        return out
    if units:
        for u in units:
            if str(u.get("name")) == str(name):
                out["unit_code"] = u.get("code")
                return out
    elif name == "عدد":
        # Tested database: عدد is Unit_Code 1.  Only used when UNIT is not
        # loaded yet; once connected, the real table wins (above).
        out["unit_code"] = 1
    return out


def article_exists(conn, code: str) -> bool:
    row = conn.cursor().execute(
        "SELECT 1 FROM dbo.ARTICLE WHERE A_Code = ?", code
    ).fetchone()
    return row is not None


def search_articles(config: dict, query: str, limit: int = 20) -> list[dict]:
    like = f"%{query}%"
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT TOP (?) A_Code, A_Name, Sel_Price, FixedBuy_Price, VahedCode "
            "FROM dbo.ARTICLE WHERE A_Code LIKE ? OR A_Name LIKE ? ORDER BY A_Code",
            int(limit), like, like,
        ).fetchall()
    return [
        {"code": r[0], "name": r[1], "sellPrice": r[2], "buyPrice": r[3], "unitCode": r[4]}
        for r in rows
    ]


def suggest_next_code(config: dict) -> str | None:
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT A_Code FROM dbo.ARTICLE WHERE A_Code IS NOT NULL "
            "ORDER BY LEN(A_Code) DESC, A_Code DESC"
        ).fetchall()
    for r in rows:
        code = str(r[0]).strip()
        if code.isdigit():
            return str(int(code) + 1).zfill(len(code))
    return "0000001"


# --------------------------------------------------------------------------
# Row building (pure — unit-tested without a database)
# --------------------------------------------------------------------------
def build_article_row(product: dict, template: dict | None = None,
                      required_columns: list[str] | None = None) -> dict:
    """Map a product dict to an ARTICLE row (column -> value), ordered.

    Only known columns are produced, plus any column that is NOT NULL without
    a default in this database (filled from the template row when possible).
    Creation_Date/Endeditdate are handled as GETDATE() by insert_article.
    """
    p = apply_defaults(product)
    code = str(p.get("code") or "").strip()
    row: dict = {
        "A_Code": code,
        "A_Code_C": code,
        "A_Name": str(p.get("name") or "").strip(),
        "Sel_Price": p.get("sell_price") or 0,
        "FixedBuy_Price": p.get("buy_price") or 0,
        "VahedCode": p.get("unit_code") if p.get("unit_code") is not None else 1,
        "Levy": p.get("levy") if p.get("levy") is not None else 10,
        "scot": p.get("scot") if p.get("scot") is not None else 0,
        "MinPrice": p.get("min_price") or 0,
        "MaxPrice": p.get("max_price") or 0,
        "A_Min": p.get("min_qty") or 0,
        "A_Max": p.get("max_qty") or 0,
        "Model": _text_or_none(p.get("model")),
        "A_Country": _text_or_none(p.get("manufacturer")),  # سازنده -> A_Country
        "Place": _text_or_none(p.get("place")),
        "Attribute": _text_or_none(p.get("description")),
        "Karton_Code": _text_or_none(p.get("karton_code")),
        "Finish_Date": _text_or_none(p.get("finish_date")),
    }
    for i in range(1, 11):
        row[f"Other{i}"] = _text_or_none(p.get(f"spec{i}"))
    row["TypeArt"] = _template_value(template, "TypeArt", 12)
    row["IsActive"] = 1
    row["Exist"] = 0  # stock is changed only by warehouse documents

    for col in TRUNCATE_50:
        if isinstance(row.get(col), str):
            row[col] = row[col][:50]

    for col in required_columns or []:
        if col in row or col in ("Creation_Date", "Endeditdate"):
            continue
        value = _template_value(template, col, None)
        if value is None:
            value = _SAFE_DEFAULTS.get(col, "")
        row[col] = value
    return row


def _text_or_none(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _template_value(template: dict | None, column: str, fallback):
    if template and template.get(column) is not None:
        return template[column]
    return fallback


def insert_sql(row: dict, date_columns: tuple[str, ...] = ("Creation_Date", "Endeditdate")):
    """Parameterized INSERT for a row dict. Returns (sql, params tuple)."""
    columns = list(row.keys())
    placeholders = ", ".join("?" for _ in columns)
    col_sql = ", ".join(quote_identifier(c) for c in columns)
    extra_sql = ""
    if date_columns:
        extra_sql = ", " + ", ".join(quote_identifier(c) for c in date_columns)
        placeholders += ", " + ", ".join("GETDATE()" for _ in date_columns)
    sql = f"INSERT INTO dbo.ARTICLE ({col_sql}{extra_sql}) VALUES ({placeholders})"
    return sql, tuple(row[c] for c in columns)


# --------------------------------------------------------------------------
# Database inspection helpers used just before INSERT (best-effort)
# --------------------------------------------------------------------------
def _required_columns(conn) -> list[str]:
    try:
        rows = conn.cursor().execute(
            "SELECT c.name FROM sys.columns c "
            "WHERE c.object_id = OBJECT_ID('dbo.ARTICLE') "
            "AND c.is_nullable = 0 AND c.is_identity = 0 AND c.is_computed = 0 "
            "AND NOT EXISTS (SELECT 1 FROM sys.default_constraints d "
            "  WHERE d.parent_object_id = c.object_id AND d.parent_column_id = c.column_id)"
        ).fetchall()
        return [r[0] for r in rows]
    except Exception:
        return []


def _article_columns(conn) -> set[str] | None:
    try:
        rows = conn.cursor().execute(
            "SELECT name FROM sys.columns WHERE object_id = OBJECT_ID('dbo.ARTICLE')"
        ).fetchall()
        return {r[0] for r in rows}
    except Exception:
        return None


def _template_row(conn) -> dict | None:
    for order in ("Creation_Date DESC", "A_Code DESC"):
        try:
            cur = conn.cursor().execute(f"SELECT TOP 1 * FROM dbo.ARTICLE ORDER BY {order}")
            row = cur.fetchone()
            if row is None:
                return None
            cols = [d[0] for d in cur.description]
            return dict(zip(cols, row))
        except Exception:
            continue
    return None


def insert_article(config: dict, product: dict, units: list[dict] | None = None) -> dict:
    """Register one new product in dbo.ARTICLE inside a transaction."""
    product = resolve_unit(product, units)
    if product.get("unit_name") and product.get("unit_code") is None:
        raise ValueError(
            f"واحد «{product['unit_name']}» در جدول UNIT دیتابیس پیدا نشد؛ "
            "از فرم یک واحد موجود انتخاب کنید.")
    code = str(product.get("code") or "").strip()
    if not product.get("name"):
        raise ValueError("نام کالا را وارد کنید.")
    if not code:
        raise ValueError("کد کالا را وارد کنید.")
    if product.get("sell_price") is None:
        raise ValueError("قیمت فروش را وارد کنید.")

    conn = get_connection(config)
    try:
        cur = conn.cursor()
        if article_exists(conn, code):
            raise ValueError(f"کالایی با کد «{code}» از قبل ثبت شده است؛ کد دیگری بدهید یا «کد بده» بگو.")
        required = _required_columns(conn)
        columns = _article_columns(conn)
        template = _template_row(conn)
        row = build_article_row(product, template=template, required_columns=required)
        if columns is not None:
            row = {c: v for c, v in row.items() if c in columns}
        date_cols = tuple(
            c for c in ("Creation_Date", "Endeditdate")
            if columns is None or c in columns
        )
        sql, params = insert_sql(row, date_cols)
        cur.execute(sql, params)
        if cur.rowcount != 1:
            raise ValueError("ثبت کالا انجام نشد؛ هیچ ردیفی درج نشد و تغییر لغو شد.")
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()
    return {"code": code, "name": str(product.get("name")).strip()}
