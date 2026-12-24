"""اتصال فقط‌خواندنی به SQL Server با pyodbc.

رشتهٔ اتصال بر پایهٔ همان منطقِ اپ Flask موجود (app.py) ساخته می‌شود:
- Instance یا Port (نه هر دو)
- SQL Auth یا Windows Auth
- حالت سازگاری SQL Server 2008 (Encrypt=off) فقط با انتخاب صریح کاربر

اصل اول پروژه: این ماژول فقط برای خواندن استفاده می‌شود؛
هیچ دستور INSERT/UPDATE/DELETE روی دیتابیس هلو صادر نمی‌کند.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from core.config import READ_ONLY, ConnectionConfig


def odbc_escape(value: Any) -> str:
    return "{" + str(value).replace("}", "}}") + "}"


def connection_string(config: ConnectionConfig, database: str | None = None) -> str:
    """ساخت Connection String استاندارد ODBC برای SQL Server."""
    if not READ_ONLY:
        raise RuntimeError("پروژه فقط در حالت فقط‌خواندنی فعال است.")
    server = config.server.strip()
    if config.instance:
        server = f"{server}\\{config.instance.strip()}"
    elif config.port:
        server = f"{server},{int(config.port)}"
    encrypt = "no" if config.legacy2008 else "yes"
    parts = [
        f"DRIVER={odbc_escape(config.driver)}",
        f"SERVER={odbc_escape(server)}",
        f"DATABASE={odbc_escape(database or 'master')}",
        f"Encrypt={encrypt}",
        "TrustServerCertificate=yes",
        "Connection Timeout=8",
    ]
    if config.auth == "windows":
        parts.append("Trusted_Connection=yes")
    else:
        parts.extend([
            f"UID={odbc_escape(config.username)}",
            f"PWD={odbc_escape(config.password)}",
        ])
    return ";".join(parts) + ";"


def probe_server(config: ConnectionConfig) -> dict[str, Any]:
    """تست اتصال + دریافت نام/نسخهٔ سرور و فهرست دیتابیس‌های آنلاین."""
    import pyodbc  # وابستگی سنگین فقط هنگام نیاز بارگذاری می‌شود

    with pyodbc.connect(connection_string(config, "master"), autocommit=True) as conn:
        cursor = conn.cursor()
        row = cursor.execute(
            "SELECT CAST(SERVERPROPERTY('ServerName') AS nvarchar(128)), "
            "CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(30)), "
            "CAST(SERVERPROPERTY('Edition') AS nvarchar(128))"
        ).fetchone()
        databases = [
            r[0]
            for r in cursor.execute(
                "SELECT name FROM sys.databases WHERE state_desc='ONLINE' ORDER BY name"
            ).fetchall()
        ]
    return {
        "serverName": row[0],
        "version": row[1],
        "edition": row[2],
        "databases": databases,
    }


@contextmanager
def connect(config: ConnectionConfig, database: str | None = None) -> Iterator[Any]:
    """زمینهٔ اتصال pyodbc؛ با خروج، اتصال بسته می‌شود."""
    import pyodbc

    conn = pyodbc.connect(connection_string(config, database), autocommit=False)
    try:
        yield conn
    finally:
        conn.close()
