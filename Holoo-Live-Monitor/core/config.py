"""پیکربندی سراسری و ثابت‌های مشترک Holoo Live SQL Monitor.

سه اصل مهم پروژه از همین‌جا اعمال می‌شوند:
1. هیچ اطلاعاتی از هلو بدون اجازه تغییر یا حذف نمی‌شود (READ_ONLY=True).
2. مستندسازی و تاریخچه در دیتابیس/فایل‌های جداگانهٔ برنامه ذخیره می‌شود.
3. تمام مستندات شامل اطلاعات واقعی و میزان اطمینان تحلیل خواهند بود.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

# --- مسیرهای پروژه ---------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
STORAGE_DIR = PROJECT_ROOT / "storage"
OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_DATABASE_DIR = OUTPUT_DIR / "database"
OUTPUT_OPERATIONS_DIR = OUTPUT_DIR / "operations"
OUTPUT_REPORTS_DIR = OUTPUT_DIR / "reports"
TEMPLATES_DIR = PROJECT_ROOT / "documentation" / "templates"
CONFIG_FILE = STORAGE_DIR / "config.json"
SESSIONS_DB = STORAGE_DIR / "sessions.db"
HISTORY_DB = STORAGE_DIR / "history.db"

# --- اصل اول: فقط خواندن از دیتابیس هلو -----------------------------------
READ_ONLY = True

# --- سطوح اطمینان مستندات --------------------------------------------------
CONFIDENCE_VERIFIED = "verified"    # قطعی — از خروجی واقعی دیتابیس خوانده شده
CONFIDENCE_INFERRED = "inferred"    # استنباط‌شده — منطقی است ولی تأیید نشده
CONFIDENCE_PENDING = "pending"      # بررسی‌نشده — هنوز شواهدی وجود ندارد
CONFIDENCE_LABELS_FA = {
    CONFIDENCE_VERIFIED: "قطعی — تأییدشده",
    CONFIDENCE_INFERRED: "استنباط‌شده — نیازمند تأیید",
    CONFIDENCE_PENDING: "بررسی‌نشده",
}

# نسخهٔ استاندارد مستندات (frontmatter documentation_version)
DOCUMENTATION_VERSION = "1.0"

# پروژه/نرم‌افزاری که مستندات به آن اشاره می‌کنند
PROJECT_NAME = "Holoo Live SQL Monitor"
SOFTWARE_NAME = "Holoo"


@dataclass
class ConnectionConfig:
    """مشخصات اتصال به SQL Server — فقط خواندنی."""

    server: str = ""
    instance: str = ""
    port: str = ""
    auth: str = "sql"                      # "sql" | "windows"
    username: str = ""
    password: str = field(default="", repr=False)
    driver: str = "ODBC Driver 17 for SQL Server"
    database: str = ""
    legacy2008: bool = True                # Encrypt=off برای SQL Server 2008

    def validate(self) -> None:
        if not self.server.strip():
            raise ValueError("نام سرور را وارد کنید.")
        if self.instance and self.port:
            raise ValueError("پورت و Instance را هم‌زمان وارد نکنید.")
        if self.auth == "sql" and (not self.username or not self.password):
            raise ValueError("نام کاربری و رمز SQL را وارد کنید.")
        if self.port:
            int(self.port)  # اعتبارسنجی عددی بودن پورت

    def to_dict(self, include_secret: bool = False) -> dict:
        data = asdict(self)
        if not include_secret:
            data.pop("password", None)
        return data


def ensure_directories() -> None:
    """ساخت پوشه‌های لازم پروژه در صورت نبودن (storage/output)."""
    for path in (
        STORAGE_DIR,
        OUTPUT_DATABASE_DIR,
        OUTPUT_OPERATIONS_DIR,
        OUTPUT_REPORTS_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)


def load_config(path: Path | None = None) -> ConnectionConfig:
    """بارگذاری پیکربندی از فایل JSON (بدون ذخیرهٔ رمز عبور)."""
    file_path = path or CONFIG_FILE
    if not file_path.exists():
        return ConnectionConfig()
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ConnectionConfig()
    known = {f for f in ConnectionConfig.__dataclass_fields__ if f != "password"}
    return ConnectionConfig(**{k: v for k, v in raw.items() if k in known})


def save_config(config: ConnectionConfig, path: Path | None = None) -> None:
    """ذخیرهٔ پیکربندی — رمز عبور هرگز روی دیسک نوشته نمی‌شود."""
    file_path = path or CONFIG_FILE
    ensure_directories()
    file_path.write_text(
        json.dumps(config.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
