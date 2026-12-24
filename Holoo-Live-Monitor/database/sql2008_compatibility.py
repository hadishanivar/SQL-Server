"""سازگاری با SQL Server 2008.

نکات واقعی نسخهٔ 2008:
- CDC وجود دارد ولی فقط در Enterprise/Developer و باید فعال شود.
- OFFSET/FETCH NEXT ندارد (از 2012 به بعد) → ROW_NUMBER().
- STRING_AGG ندارد (از 2017) → FOR XML PATH.
- رمزنگاری TLS پیش‌فرض مدرن ندارد؛ حالت سازگاری Encrypt=off فقط
  با انتخاب صریح کاربر و در شبکهٔ مطمئن.
"""
from __future__ import annotations

import re

# نسخه‌هایی که CDC را از نظر Edition پشتیبانی می‌کنند
_CDC_EDITIONS = ("Enterprise", "Developer", "Evaluation")

# سطوح سازگاری SQL Server 2008
COMPATIBILITY_LEVEL_2008 = 100


def parse_product_version(version: str) -> tuple[int, ...]:
    """'10.0.6000.29' → (10, 0, 6000, 29)"""
    parts: list[int] = []
    for chunk in re.findall(r"\d+", version or ""):
        parts.append(int(chunk))
    return tuple(parts)


def is_sql_server_2008(version: str) -> bool:
    return parse_product_version(version)[:1] == (10,)


def supports_cdc(edition: str, product_version: str) -> bool:
    """بررسی اینکه آیا این نسخه/Edition از CDC پشتیبانی می‌کند.

    طبق طرح: اگر قابل استفاده نباشد، سراغ Triggerهای کنترل‌شده می‌رویم.
    """
    if not is_sql_server_2008(product_version) and parse_product_version(product_version) < (11,):
        # قبل از 2012 هم فقط Editionهای بالا CDC دارند؛ منطق یکسان است
        pass
    return any(name in (edition or "") for name in _CDC_EDITIONS)


def recommended_strategy(edition: str, product_version: str) -> str:
    """استراتژی پیشنهادی تشخیص تغییر: 'cdc' یا 'trigger'."""
    return "cdc" if supports_cdc(edition, product_version) else "trigger"


def paginate_sql(select_sql: str, order_by: str, page: int, page_size: int) -> str:
    """صفحه‌بندی سازگار با 2008 بدون OFFSET/FETCH (با ROW_NUMBER).

    `select_sql` باید با SELECT شروع شود و ستون مرتب‌سازی موجود باشد.
    """
    if page < 1:
        raise ValueError("شماره صفحه باید ۱ یا بیشتر باشد.")
    if page_size < 1:
        raise ValueError("اندازه صفحه باید ۱ یا بیشتر باشد.")
    if not select_sql.strip().upper().startswith("SELECT"):
        raise ValueError("فقط دستور SELECT صفحه‌بندی می‌شود.")
    offset = (page - 1) * page_size
    inner = select_sql.rstrip().rstrip(";")
    return (
        f"SELECT * FROM (\n"
        f"    SELECT ROW_NUMBER() OVER (ORDER BY {order_by}) AS __rn__,\n"
        f"           {_strip_select(inner)}\n"
        f") AS __paged__\n"
        f"WHERE __rn__ > {offset} AND __rn__ <= {offset + page_size}\n"
        f"ORDER BY __rn__"
    )


def _strip_select(select_sql: str) -> str:
    """حذف کلمهٔ SELECT ابتدای عبارت (با در نظر گرفتن SELECT DISTINCT)."""
    return re.sub(r"^SELECT\s+(DISTINCT\s+)?", "", select_sql.strip(), count=1, flags=re.IGNORECASE)


def connection_options_for_2008(legacy2008: bool) -> dict[str, str]:
    """گزینه‌های اتصال مخصوص حالت سازگاری 2008."""
    return {
        "Encrypt": "no" if legacy2008 else "yes",
        "TrustServerCertificate": "yes",
        "Connection Timeout": "8",
    }
