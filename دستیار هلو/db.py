"""Holoo database layer for «دستیار هلو» — register products in dbo.ARTICLE.

Connection settings are identical to the main program (برنامه/app.py):
server / instance / port / Windows-or-SQL auth / ODBC driver / legacy-2008
encryption toggle.  Default database is Holoo1 on the local server «.» with
Windows authentication, exactly as in the field-map documents.

Rules implemented here come from holoo-product-fields-db-map-2.md (§14),
which supersedes v1 where they conflict:
  * A_Code is the internal auto-generated varchar(7) PK; the user's visible
    code lives only in A_Code_C (not unique — we check duplicates ourselves).
  * IncField is an IDENTITY column — never inserted, never updated.
  * New-record pattern (§7): the listed columns are explicitly 0/1/30/12;
    the listed NULL columns are simply not inserted (they stay NULL).
  * Every registration also writes one ArticlePrice history row, in the
    same transaction (§14-4).
  * Creation_Date / Endeditdate are set by SQL Server (GETDATE()).
  * All values are query parameters; writes run in a transaction (§14-4).
"""
from __future__ import annotations

from product_fields import apply_defaults, suggested_sell_price

DEFAULT_DATABASE = "Holoo1"

# Columns Holoo explicitly sets to 0 on a new article (map2 §7 + §14-2).
# Product-provided values override these where a field maps to them.
ZERO_COLUMNS = [
    "Buy_Price", "EndBuy_Price", "Exist", "Exist2", "A_Min", "A_Max",
    "FewTakhfif", "DarsadTakhfif", "KartonSelPrice", "scot", "SelectOrNo",
    "SerialUsage", "Type_Anbar_C", "TypePay", "PricePay", "HazArtSelect",
    "Mekhrajkar", "Javahersaz", "Abkari_Ojrat", "Sakht_Ojrat", "IsAbkari",
    "IsSakht", "PriceTakhfif", "WeightUnit", "Choice", "ParchehClcType",
    "WebId", "Synced", "SendToSite", "Forosh_Ojrat", "CheckSize",
    "A_MinReq", "A_MaxReq", "Sigar_Levy", "Sigar_Scot", "First_Weight",
    "EshantionCount", "FixedBuy_Price", "Tool", "Ghotr", "PLUNo",
]

# Columns Holoo sets to 1 on a new article (IsActive is user-controlled).
ONE_COLUMNS = ["Include_Tax", "ReqRadifForAhan", "UseInPortable", "ArtForKiosk"]

# varchar(50) columns in the tested database — truncate instead of failing.
TRUNCATE_50 = ("Model", "Place", "Karton_Code", "A_Country")


def quote_identifier(value: str) -> str:
    return "[" + str(value).replace("]", "]]") + "]"


def _odbc_escape(value) -> str:
    return "{" + str(value).replace("}", "}}") + "}"


# --------------------------------------------------------------------------
# Connection (same style as the main program)
# --------------------------------------------------------------------------
# Preferred SQL Server ODBC drivers, newest first (auto-detection order).
SQLSERVER_DRIVERS_PREFERENCE = [
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "SQL Server Native Client 11.0",
    "Microsoft SQL Server Native Client 10.0",
    "SQL Server",
]
DEFAULT_DRIVER = "ODBC Driver 17 for SQL Server"


def installed_odbc_drivers() -> list[str]:
    """ODBC drivers registered on this machine ([] when pyodbc is absent)."""
    try:
        import pyodbc

        return [str(name) for name in pyodbc.drivers()]
    except Exception:
        return []


def resolve_driver(config: dict) -> str:
    """Pick the configured driver if installed, else the best installed one.

    The packaged app is 64-bit, so only 64-bit drivers are visible to it.
    When nothing suitable is installed we fall back to the configured
    name; the connection then fails with a clear IM002 explanation
    (see get_connection).
    """
    wanted = str(config.get("driver") or "").strip()
    installed = installed_odbc_drivers()
    if installed:
        if wanted:
            for name in installed:
                if name.lower() == wanted.lower():
                    return name
        for preferred in SQLSERVER_DRIVERS_PREFERENCE:
            for name in installed:
                if name.lower() == preferred.lower():
                    return name
        sql_drivers = [n for n in installed if "sql" in n.lower()]
        if sql_drivers:
            return sql_drivers[0]
    return wanted or DEFAULT_DRIVER


def connection_string(config: dict, database: str | None = None) -> str:
    driver = resolve_driver(config)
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
    try:
        return pyodbc.connect(connection_string(config, database), autocommit=False)
    except pyodbc.Error as exc:
        message = str(exc)
        if "IM002" in message or "Data source name not found" in message:
            installed = installed_odbc_drivers()
            found = "، ".join(installed) if installed else "هیچ‌کدام"
            raise RuntimeError(
                "درایور ODBC مایکروسافت برای SQL Server روی این سیستم نصب نیست یا پیدا نشد "
                "(خطای IM002). برنامه ۶۴ بیتی است؛ باید «ODBC Driver 17» یا «ODBC Driver 18 "
                "for SQL Server» نسخهٔ ۶۴ بیتی نصب باشد (درایور ۳۲ بیتی توسط این برنامه دیده "
                "نمی‌شود). درایورهای نصب‌شدهٔ فعلی: " + found +
                ". راهنمای نصب: فایل ODBC-prerequisites.txt داخل نصاب برنامه."
            ) from exc
        if ("08001" in message or "Login timeout" in message
                or "Error Locating Server" in message
                or "Server is not found" in message
                or "network-related" in message):
            raise RuntimeError(
                "سرور SQL Server پیدا نشد یا در دسترس نیست (خطای 08001). این موارد را چک کنید: "
                "۱) سرویس SQL Server روی کامپیوتر سرور باید Running باشد (services.msc) و برای "
                "Instanceـهای نام‌دار، سرویس SQL Server Browser هم روشن باشد. "
                "۲) نام سرور و Instance در تنظیمات دقیقاً همان باشد که برنامه هلو استفاده می‌کند "
                "(پیش‌فرض: سرور «.» روی همین کامپیوتر؛ برای SQLEXPRESS نام Instance را هم وارد کنید). "
                "۳) در SQL Server Configuration Manager پروتکل‌های TCP/IP و Named Pipes آن Instance "
                "فعال باشند. ۴) اگر سرور روی کامپیوتر دیگری است: فایروال/پورت 1433 باز باشد و معمولاً "
                "باید با SQL Authentication وارد شوید. ۵) برای SQL Server 2008 قدیمی، تیک "
                "«حالت سازگاری SQL Server 2008» را در تنظیمات بزنید."
            ) from exc
        raise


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
    """dbo.UNIT — VahedCode in ARTICLE is a FK to Unit_Code (field map §10)."""
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT Unit_Code, Unit_Name, Unit_Few FROM dbo.UNIT ORDER BY Unit_Code"
        ).fetchall()
    return [{"code": r[0], "name": r[1], "few": r[2]} for r in rows]


def resolve_unit(product: dict, units: list[dict] | None) -> dict:
    """Fill unit_code from a spoken unit_name (DB units first, عدد fallback).

    With no spoken unit the code stays None on purpose: the assistant asks
    for the unit explicitly instead of silently assuming «عدد».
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


# --------------------------------------------------------------------------
# Code generation (pure helper + DB queries)
# --------------------------------------------------------------------------
def next_code_from(codes, width: int = 7) -> str:
    """Next numeric code after the largest all-digit code in ``codes``.

    Padding: at least ``width`` digits (A_Code is varchar(7)); if the largest
    code is longer, keep its length.  Non-numeric codes are ignored.
    """
    best_value = 0
    best_len = width
    for raw in codes or []:
        code = str(raw or "").strip()
        if code.isdigit():
            value = int(code)
            if value >= best_value:
                best_value = value
                best_len = max(best_len, len(code))
    nxt = str(best_value + 1).zfill(best_len)
    if len(nxt) > 7 and width == 7 and best_value + 1 > 9_999_999:
        raise ValueError("کد داخلی کالا (۷ رقمی) پر شده است؛ با مدیر سیستم مشورت کنید.")
    return nxt


def _generate_internal_code(cur) -> str:
    rows = cur.execute(
        "SELECT TOP 100 A_Code FROM dbo.ARTICLE ORDER BY LEN(A_Code) DESC, A_Code DESC"
    ).fetchall()
    return next_code_from([r[0] for r in rows], width=7)


def suggest_next_code(config: dict) -> str | None:
    """Suggest the next *display* code (A_Code_C) — what the user sees/types."""
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT TOP 100 A_Code_C FROM dbo.ARTICLE WHERE A_Code_C IS NOT NULL "
            "ORDER BY LEN(A_Code_C) DESC, A_Code_C DESC"
        ).fetchall()
    return next_code_from([r[0] for r in rows], width=7)


# --------------------------------------------------------------------------
# Search / find (display code is A_Code_C — what Holoo lists and searches)
# --------------------------------------------------------------------------
def _article_dict(row) -> dict:
    return {
        "internalCode": row[0],
        "code": row[1],
        "name": row[2],
        "sellPrice": row[3] if len(row) > 3 else None,
        "buyPrice": row[4] if len(row) > 4 else None,
        "unitCode": row[5] if len(row) > 5 else None,
    }


def search_articles(config: dict, query: str, limit: int = 20) -> list[dict]:
    like = f"%{query}%"
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT TOP (?) A_Code, A_Code_C, A_Name, Sel_Price, FixedBuy_Price, VahedCode "
            "FROM dbo.ARTICLE WHERE A_Code_C LIKE ? OR A_Code LIKE ? OR A_Name LIKE ? "
            "ORDER BY A_Code_C",
            int(limit), like, like, like,
        ).fetchall()
    return [_article_dict(r) for r in rows]


def find_articles(config: dict, query: str, limit: int = 5) -> list[dict]:
    """Exact-ish lookup used before delete: display code, internal code or name."""
    like = f"%{query}%"
    with get_connection(config) as conn:
        rows = conn.cursor().execute(
            "SELECT TOP (?) A_Code, A_Code_C, A_Name FROM dbo.ARTICLE "
            "WHERE A_Code_C = ? OR A_Code = ? OR A_Name LIKE ? ORDER BY A_Code_C",
            int(limit), query, query, like,
        ).fetchall()
    return [_article_dict(r) for r in rows]


def display_code_exists(cur, display_code: str) -> bool:
    row = cur.execute(
        "SELECT 1 FROM dbo.ARTICLE WHERE A_Code_C = ?", display_code
    ).fetchone()
    return row is not None


# --------------------------------------------------------------------------
# Row building (pure — unit-tested without a database)
# --------------------------------------------------------------------------
def _text_or_none(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value):
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def build_article_row(product: dict, internal_code: str | None = None) -> dict:
    """Map a product dict to an ARTICLE row (column -> value), ordered.

    ``internal_code`` is the generated A_Code (PK).  Optional text/number
    columns are included only when the user actually provided them, so the
    NULL columns of map2 §7 stay NULL.  Patterned 0/1/30/12 columns are
    always explicit.  IncField (IDENTITY) is never included.
    """
    p = apply_defaults(product)
    display_code = str(p.get("code") or "").strip()
    sell = p.get("sell_price")
    if sell is None:
        sell = suggested_sell_price(p) or 0

    row: dict = {
        "A_Code": internal_code or display_code,
        "A_Code_C": display_code,
        "A_Name": str(p.get("name") or "").strip(),
        "Sel_Price": sell,
        "FixedBuy_Price": p.get("buy_price") or 0,
        "Buy_Price": p.get("avg_buy_price") or 0,
        "EndBuy_Price": p.get("last_buy_price") or 0,
        "VahedCode": p.get("unit_code") if p.get("unit_code") is not None else 1,
        "Levy": p.get("levy") if p.get("levy") is not None else 10,
        "scot": p.get("scot") if p.get("scot") is not None else 0,
        "MinPrice": p.get("min_price") or 0,
        "MaxPrice": p.get("max_price") or 0,
        "A_Min": p.get("min_qty") or 0,
        "A_Max": p.get("max_qty") or 0,
        "Exist": p.get("stock_qty") or 0,
        "Exist2": p.get("karton_stock") or 0,
        "KartonSelPrice": p.get("karton_sell_price") or 0,
        "SerialUsage": 1 if p.get("serial_usage") else 0,
        "Include_HazHaml": 1 if p.get("include_hazhaml") else 0,
        "TypePay": _int_or_none(p.get("transport_method")) or 0,
        "PricePay": p.get("transport_amount") or 0,
        "HazArtSelect": _int_or_none(p.get("haz_select")) or 0,
        "TypeArt": 12,
        "IsActive": 0 if p.get("is_active") is False else 1,
        "TimeService": 30,
    }
    # Patterned columns Holoo always writes on a new article (map2 §7).
    for col in ZERO_COLUMNS:
        row.setdefault(col, 0)
    for col in ONE_COLUMNS:
        row.setdefault(col, 1)

    # Optional columns: insert only what the user provided (NULL pattern).
    optional = {
        "Model": p.get("model"),
        "A_Country": p.get("manufacturer"),   # سازنده -> A_Country
        "Place": p.get("place"),
        "Attribute": p.get("description"),
        "Karton_Code": p.get("karton_code"),
        "Finish_Date": _text_or_none(p.get("finish_date")),
        "A_codeIdTax": p.get("tax_id"),
        "DarsadForush": p.get("darsad_forush"),
        "DarsadPorsant": p.get("darsad_porsant"),
        "Sel_Dollar": p.get("sell_dollar"),
        "Buy_Dollar": p.get("buy_dollar"),
        "Karton": p.get("karton_count"),
    }
    for i in range(1, 11):
        optional[f"Other{i}"] = p.get(f"spec{i}")
    numeric_optional = {"DarsadForush", "DarsadPorsant", "Sel_Dollar", "Buy_Dollar", "Karton"}
    for col, value in optional.items():
        if col in numeric_optional:
            num = _int_or_none(value)
            if num is not None:
                row[col] = num
            continue
        text = _text_or_none(value)
        if text is not None:
            row[col] = text[:50] if col in TRUNCATE_50 else text
    return row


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


ARTICLE_PRICE_SQL = (
    "INSERT INTO dbo.ArticlePrice "
    "(A_Code, SelID, Sel_Price, PoshakID, ModifyDate, Min_Price, Max_Price, "
    "TakhfifRialy, DarsadTakhfif, Buy_ID) "
    "VALUES (?, 1, ?, 0, GETDATE(), ?, ?, 0, 0, 0)"
)


def _article_columns(conn) -> set[str] | None:
    try:
        rows = conn.cursor().execute(
            "SELECT name FROM sys.columns WHERE object_id = OBJECT_ID('dbo.ARTICLE')"
        ).fetchall()
        return {r[0] for r in rows}
    except Exception:
        return None


def insert_article(config: dict, product: dict, units: list[dict] | None = None) -> dict:
    """Register one new product (§14-4): generate A_Code, insert ARTICLE +
    ArticlePrice in one transaction.  Returns display + internal codes."""
    product = resolve_unit(product, units)
    display_code = str(product.get("code") or "").strip()
    if not product.get("name"):
        raise ValueError("نام کالا را وارد کنید.")
    if not display_code:
        raise ValueError("کد کالا را وارد کنید.")
    if product.get("unit_name") and product.get("unit_code") is None:
        raise ValueError(
            f"واحد «{product['unit_name']}» در جدول UNIT دیتابیس پیدا نشد؛ "
            "از فرم یک واحد موجود انتخاب کنید.")

    conn = get_connection(config)
    try:
        cur = conn.cursor()
        if display_code_exists(cur, display_code):
            raise ValueError(
                f"کالایی با کد نمایشی «{display_code}» از قبل ثبت شده است؛ "
                "کد دیگری بدهید یا «کد بده» بگو.")
        internal_code = _generate_internal_code(cur)
        row = build_article_row(product, internal_code=internal_code)
        columns = _article_columns(conn)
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
        # Price-history row, same transaction (map2 §14-4 step 5).
        cur.execute(
            ARTICLE_PRICE_SQL,
            internal_code,
            row.get("Sel_Price", 0),
            row.get("MinPrice", 0),
            row.get("MaxPrice", 0),
        )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()
    return {
        "code": display_code,
        "internalCode": internal_code,
        "name": str(product.get("name")).strip(),
    }


def delete_article(config: dict, internal_code: str) -> dict:
    """Physical delete (§14-4 step 8): pictures, price history, then ARTICLE.
    COMMENT rows intentionally remain, exactly like Holoo's own delete."""
    conn = get_connection(config)
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT A_Code, A_Code_C, A_Name FROM dbo.ARTICLE WHERE A_Code = ?",
            internal_code,
        ).fetchone()
        if row is None:
            raise ValueError("این کالا در دیتابیس پیدا نشد (شاید قبلاً حذف شده است).")
        name = row[2]
        display = row[1]
        cur.execute("DELETE FROM dbo.HLOPictures WHERE Code = ?", internal_code)
        cur.execute("DELETE FROM dbo.ArticlePrice WHERE A_Code = ?", internal_code)
        cur.execute("DELETE FROM dbo.ARTICLE WHERE A_Code = ?", internal_code)
        if cur.rowcount != 1:
            raise ValueError("حذف کالا انجام نشد؛ هیچ ردیفی حذف نشد و تغییر لغو شد.")
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        conn.close()
    return {"internalCode": internal_code, "code": display, "name": name}
