"""Connection helpers for read-only inspection of SQL Server 2008+.

The connection string format mirrors ``app.connection_string`` so the
inspector and the web app behave the same way (instance vs. port,
``--legacy2008`` disabling TLS encryption, Windows or SQL auth).
"""
from __future__ import annotations

DEFAULT_DRIVER = "ODBC Driver 17 for SQL Server"


def odbc_escape(value: object) -> str:
    """Escape a value for use inside an ODBC connection string."""
    return "{" + str(value).replace("}", "}}") + "}"


def build_connection_string(
    *,
    server: str,
    database: str,
    auth: str = "sql",
    username: str | None = None,
    password: str | None = None,
    instance: str | None = None,
    port: str | int | None = None,
    driver: str = DEFAULT_DRIVER,
    encrypt: bool = True,
) -> str:
    """Build an ODBC connection string for the target database.

    Raises ``ValueError`` on missing/invalid input so the CLI can report
    problems before touching the network.
    """
    server = (server or "").strip()
    if not server:
        raise ValueError("نام سرور وارد نشده است.")
    if not (database or "").strip():
        raise ValueError("نام دیتابیس وارد نشده است.")
    instance = (instance or "").strip()
    port_text = str(port).strip() if port is not None else ""
    if instance and port_text:
        raise ValueError("پورت و Instance را هم‌زمان نمی‌توان وارد کرد.")

    target = server
    if instance:
        target = f"{server}\\{instance}"
    elif port_text:
        try:
            port_number = int(port_text)
        except ValueError as exc:
            raise ValueError("پورت باید عدد صحیح باشد.") from exc
        target = f"{server},{port_number}"

    parts = [
        f"DRIVER={odbc_escape(driver)}",
        f"SERVER={odbc_escape(target)}",
        f"DATABASE={odbc_escape(database.strip())}",
        f"Encrypt={'yes' if encrypt else 'no'}",
        "TrustServerCertificate=yes",
        "Connection Timeout=8",
    ]
    if auth == "windows":
        parts.append("Trusted_Connection=yes")
    elif auth == "sql":
        if not (username or "").strip():
            raise ValueError("نام کاربری SQL وارد نشده است.")
        if password is None or password == "":
            raise ValueError("رمز SQL وارد نشده است.")
        parts.append(f"UID={odbc_escape(username.strip())}")
        parts.append(f"PWD={odbc_escape(password)}")
    else:
        raise ValueError("روش ورود نامعتبر است (sql یا windows).")
    return ";".join(parts) + ";"


def connect(connection_string: str):
    """Open a connection. ``pyodbc`` is imported lazily so the rest of the
    package (and its tests) work without the ODBC stack installed."""
    try:
        import pyodbc
    except ImportError as exc:
        raise RuntimeError(
            "ماژول pyodbc نصب نیست. ابتدا requirements.txt را نصب کنید "
            "و Microsoft ODBC Driver را روی ویندوز داشته باشید."
        ) from exc
    # autocommit=True: a read-only session must never leave an open transaction.
    return pyodbc.connect(connection_string, autocommit=True)
