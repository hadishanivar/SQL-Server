"""نسخه‌بندی مستندات — ذخیرهٔ خودکار با نسخه‌بندی (طبق طرح).

قواعد:
- database-full-documentation.md: هر ساختار جدید، نسخهٔ قبلی بایگانی می‌شود
  و فایل اصلی با تاریخ جدید جایگزین می‌شود.
- فایل عملیات مثلاً invoice_create-2026-12-24.md؛ اگر همان روز تکرار شود
  → invoice_create-2026-12-24-v2.md و ...

کاملاً خالص و قابل تست با مسیرهای موقت.
"""
from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

_VERSION_RE = re.compile(r"-v(\d+)$")

# الگوی نام فایل عملیات: <slug>-<YYYY-MM-DD>[-vN].md
OPERATION_FILE_RE = re.compile(
    r"^(?P<slug>.+)-(?P<date>\d{4}-\d{2}-\d{2})(?:-v(?P<version>\d+))?$"
)


def document_version(path: Path) -> int:
    """شمارهٔ نسخهٔ فعلی فایل (بدون نسخه = 1)."""
    match = _VERSION_RE.search(path.stem)
    return int(match.group(1)) if match else 1


def base_path(path: Path) -> Path:
    """حذف پسوند -vN از نام فایل."""
    stem = _VERSION_RE.sub("", path.stem)
    return path.with_name(stem + path.suffix)


def next_version_path(path: Path) -> Path:
    """مسیر نسخهٔ بعدی اگر فایل موجود است؛ خود فایل اگر نبود.

    invoice.md موجود → invoice-v2.md
    invoice.md و invoice-v2.md موجود → invoice-v3.md
    """
    if not path.exists():
        return path
    stem = _VERSION_RE.sub("", path.stem)
    version = document_version(path)
    while True:
        version += 1
        candidate = path.with_name(f"{stem}-v{version}{path.suffix}")
        if not candidate.exists():
            return candidate


def unique_path(path: Path) -> Path:
    """مسیر یکتا بدون روی‌نویسی (برای بایگانی)."""
    if not path.exists():
        return path
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return path.with_name(f"{path.stem}-{stamp}{path.suffix}")


def archive_file(path: Path, archive_dir: Path) -> Path | None:
    """انتقال فایل موجود به پوشهٔ بایگانی؛ اگر نبود None."""
    if not path.exists():
        return None
    archive_dir.mkdir(parents=True, exist_ok=True)
    target = unique_path(archive_dir / path.name)
    shutil.move(str(path), str(target))
    return target


def operation_filename(slug: str, when: datetime | None = None, version: int = 1) -> str:
    """نام استاندارد فایل مستندات عملیات: invoice_create-2026-12-24.md"""
    moment = when or datetime.now()
    suffix = "" if version <= 1 else f"-v{version}"
    return f"{slug}-{moment.strftime('%Y-%m-%d')}{suffix}.md"


def parse_operation_filename(name: str) -> dict | None:
    """خواندن slug/تاریخ/نسخه از نام فایل عملیات."""
    match = OPERATION_FILE_RE.match(Path(name).stem)
    if not match:
        return None
    return {
        "slug": match.group("slug"),
        "date": match.group("date"),
        "version": int(match.group("version") or 1),
    }


def next_operation_path(directory: Path, slug: str, when: datetime | None = None) -> Path:
    """مسیر یکتای فایل عملیات برای امروز (با در نظر گرفتن نسخه‌های قبلی)."""
    moment = when or datetime.now()
    candidate = directory / operation_filename(slug, moment)
    return next_version_path(candidate)
