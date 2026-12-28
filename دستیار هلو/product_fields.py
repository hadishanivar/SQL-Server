"""Field map for the Holoo «معرفی کالا» form -> dbo.ARTICLE columns.

Source of truth: holoo-product-fields-db-map.md (in this folder) — the result
of a practical test on Holoo 9.6 / database Holoo1 where every form field was
filled, saved inside Holoo, and then read back from ARTICLE.

Internal product keys are stable English names; the frontend form, the chat
parser and the database layer all use them.  Only db.py knows SQL columns.
"""
from __future__ import annotations

import re

# (key, Persian label, ARTICLE column(s), kind, required_to_register)
# kind: text | money | percent | unit | date | specs are generated separately.
FIELDS: list[dict] = [
    {"key": "name", "label": "نام کالا", "column": "A_Name", "kind": "text", "required": True},
    {"key": "code", "label": "کد کالا", "column": "A_Code + A_Code_C", "kind": "text", "required": True},
    {"key": "sell_price", "label": "قیمت فروش", "column": "Sel_Price", "kind": "money", "required": True},
    {"key": "buy_price", "label": "قیمت خرید ثابت", "column": "FixedBuy_Price", "kind": "money", "required": False},
    {"key": "unit_code", "label": "واحد", "column": "VahedCode", "kind": "unit", "required": False},
    {"key": "levy", "label": "مالیات (درصد)", "column": "Levy", "kind": "percent", "required": False},
    {"key": "scot", "label": "عوارض (درصد)", "column": "scot", "kind": "percent", "required": False},
    {"key": "min_price", "label": "حداقل فروش", "column": "MinPrice", "kind": "money", "required": False},
    {"key": "max_price", "label": "حداکثر فروش", "column": "MaxPrice", "kind": "money", "required": False},
    {"key": "min_qty", "label": "حداقل موجودی", "column": "A_Min", "kind": "number", "required": False},
    {"key": "max_qty", "label": "حداکثر موجودی", "column": "A_Max", "kind": "number", "required": False},
    {"key": "model", "label": "مدل", "column": "Model", "kind": "text", "required": False},
    # Quirk from the field test: «سازنده» in the form is stored in A_Country.
    {"key": "manufacturer", "label": "سازنده", "column": "A_Country", "kind": "text", "required": False},
    {"key": "place", "label": "مکان", "column": "Place", "kind": "text", "required": False},
    {"key": "finish_date", "label": "تاریخ انقضا", "column": "Finish_Date", "kind": "date", "required": False},
    {"key": "karton_code", "label": "کد کارتن", "column": "Karton_Code", "kind": "text", "required": False},
    {"key": "description", "label": "توضیحات", "column": "Attribute", "kind": "text", "required": False},
]

SPEC_COUNT = 10
for i in range(1, SPEC_COUNT + 1):
    FIELDS.append({
        "key": f"spec{i}",
        "label": f"مشخصات فنی {i}",
        "column": f"Other{i}",
        "kind": "text",
        "required": False,
        "spec_index": i,
    })

FIELD_BY_KEY = {f["key"]: f for f in FIELDS}
ALLOWED_KEYS = set(FIELD_BY_KEY) | {"unit_name"}

# Defaults verified in the field test (article 0101003 before/after).
DEFAULTS = {
    "levy": 10,
    "scot": 0,
    "buy_price": 0,
    "min_price": 0,
    "max_price": 0,
    "min_qty": 0,
    "max_qty": 0,
}

# Column lengths known from the field test — used for validation warnings.
COLUMN_MAXLEN = {
    "model": 50,        # Model varchar(50)
    "place": 50,        # Place varchar(50)
    "karton_code": 50,  # guestimated from form; warning only
    "name": 100,
    "code": 50,
}

_PERSIAN_RE = re.compile(r"[\u0600-\u06FF]")


def has_persian(text: str) -> bool:
    return bool(_PERSIAN_RE.search(str(text or "")))


def blank_product() -> dict:
    product = {f["key"]: None for f in FIELDS}
    product["unit_name"] = None
    return product


def apply_defaults(product: dict) -> dict:
    """Return a copy with safe defaults filled (only for empty optional fields)."""
    out = dict(product)
    for key, value in DEFAULTS.items():
        if out.get(key) is None:
            out[key] = value
    return out


def missing_required(product: dict, units: list[dict] | None = None) -> list[str]:
    """Keys still needed before the product may be registered.

    name / code / sell_price are always required.  Unit must be chosen
    explicitly (spoken name that exists in UNIT, or a unit_code) — the
    assistant asks for it instead of silently assuming «عدد», because a
    kilo-priced product registered as pieces would corrupt pricing.  The
    database layer still falls back to عدد at insert time as a last resort.
    """
    missing = []
    for f in FIELDS:
        if not f["required"]:
            continue
        value = product.get(f["key"])
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(f["key"])
    if product.get("unit_code") is None:
        unit_name = product.get("unit_name")
        names = {str(u.get("name")) for u in units} if units else set()
        if not unit_name or (units is not None and unit_name not in names):
            missing.append("unit_code")
    return missing


def warnings_for(product: dict) -> list[str]:
    """Human warnings shown before registration (never blocks by itself)."""
    warnings: list[str] = []
    # Other7..Other10 are varchar(4000) in the tested database: Persian text
    # is destroyed (stored as ?????). Other1..Other6 are nvarchar and safe
    # when written with parameters / N'' prefix.
    bad_specs = [
        f"مشخصات فنی {i}"
        for i in range(7, 11)
        if has_persian(str(product.get(f"spec{i}") or ""))
    ]
    if bad_specs:
        warnings.append(
            "هشدار: «" + "، ".join(bad_specs) + "» فارسی است ولی ستون‌های Other7 تا Other10 در هلو varchar "
            "هستند و فارسی در آن‌ها به «؟» تبدیل می‌شود. بهتر است انگلیسی بنویسی یا این مشخصات را به "
            "Other1 تا Other6 منتقل کنی."
        )
    buy, sell = product.get("buy_price"), product.get("sell_price")
    if buy is not None and sell is not None and sell < buy:
        warnings.append("توجه: قیمت فروش کمتر از قیمت خرید است.")
    lo, hi = product.get("min_price"), product.get("max_price")
    if lo and hi and lo > hi:
        warnings.append("توجه: حداقل فروش از حداکثر فروش بزرگ‌تر است.")
    if sell is not None and lo and sell < lo:
        warnings.append("توجه: قیمت فروش پایین‌تر از حداقل فروش است.")
    if sell is not None and hi and sell > hi:
        warnings.append("توجه: قیمت فروش بالاتر از حداکثر فروش است.")
    for key, limit in COLUMN_MAXLEN.items():
        value = product.get(key)
        if isinstance(value, str) and len(value) > limit:
            warnings.append(f"توجه: «{FIELD_BY_KEY[key]['label']}» طولانی‌تر از {limit} کاراکتر است و شاید کوتاه شود.")
    if product.get("code") and not re.fullmatch(r"[A-Za-z0-9_-]+", str(product["code"]).strip()):
        warnings.append("توجه: کد کالا بهتر است فقط عدد/حرف انگلیسی باشد (مثل 0101004).")
    return warnings
