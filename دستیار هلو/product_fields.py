"""Field map for the Holoo «معرفی کالا» form -> dbo.ARTICLE columns.

Sources of truth (in this folder):
  * holoo-product-fields-db-map.md  — first practical test (v1)
  * holoo-product-fields-db-map-2.md — second test with REAL keyboard typing,
    which corrected several v1 «not saved» findings.  Where the two disagree,
    v2 wins (see product_instructions.py for the correction list).

Key v2 facts encoded here:
  * The user's visible product code is ``A_Code_C`` only.  ``A_Code`` is the
    internal auto-generated primary key (varchar(7)) — db.py generates it.
  * «درصد فروش» -> DarsadForush, «درصد واسطه» -> DarsadPorsant (NOT the
    similarly named Takhfif columns, which this form never touches).
  * A_Min/A_Max/Exist/Exist2/EndBuy_Price/Buy_Price ARE stored by the form
    when typed for real; v1's zeroes were an automation artifact.
  * Sell price can be auto-computed by Holoo's own formula:
    EndBuy_Price x (1 + DarsadForush/100).

Internal product keys are stable English names; the frontend form, the chat
parser and the database layer all use them.  Only db.py knows SQL columns.
"""
from __future__ import annotations

import re

# (key, Persian label, ARTICLE column(s), kind, required_to_register)
# kind: text | money | percent | number | unit | date | bool | select
# Field order below is also the form order in the UI (grouped like Holoo:
# main panel, financial tab, specs tab, carton tab, transport tab, specs).
FIELDS: list[dict] = [
    # --- main panel «مشخصات اصلي» ---
    {"key": "name", "label": "نام کالا", "column": "A_Name", "kind": "text", "required": True},
    {"key": "code", "label": "کد کالا (نمایشی)", "column": "A_Code_C", "kind": "text", "required": True},
    {"key": "is_active", "label": "کالا فعال باشد", "column": "IsActive", "kind": "bool", "required": False},
    {"key": "sell_price", "label": "قیمت فروش", "column": "Sel_Price", "kind": "money", "required": True},
    {"key": "buy_price", "label": "قیمت خرید ثابت", "column": "FixedBuy_Price", "kind": "money", "required": False},
    {"key": "avg_buy_price", "label": "میانگین قیمت خرید", "column": "Buy_Price", "kind": "money", "required": False},
    {"key": "last_buy_price", "label": "آخرین قیمت خرید", "column": "EndBuy_Price", "kind": "money", "required": False},
    {"key": "darsad_forush", "label": "درصد فروش", "column": "DarsadForush", "kind": "percent", "required": False},
    {"key": "unit_code", "label": "واحد", "column": "VahedCode", "kind": "unit", "required": False},
    {"key": "stock_qty", "label": "تعداد (موجودی اولیه)", "column": "Exist", "kind": "number", "required": False},
    {"key": "min_qty", "label": "حداقل مقدار", "column": "A_Min", "kind": "number", "required": False},
    {"key": "max_qty", "label": "حداکثر مقدار", "column": "A_Max", "kind": "number", "required": False},
    {"key": "levy", "label": "مالیات (درصد)", "column": "Levy", "kind": "percent", "required": False},
    {"key": "scot", "label": "عوارض (درصد)", "column": "scot", "kind": "percent", "required": False},
    # --- financial tab «مشخصات مالي» ---
    {"key": "min_price", "label": "حداقل فروش", "column": "MinPrice", "kind": "money", "required": False},
    {"key": "max_price", "label": "حداکثر فروش", "column": "MaxPrice", "kind": "money", "required": False},
    {"key": "darsad_porsant", "label": "درصد واسطه", "column": "DarsadPorsant", "kind": "percent", "required": False},
    {"key": "sell_dollar", "label": "فروش به ارز", "column": "Sel_Dollar", "kind": "number", "required": False},
    {"key": "buy_dollar", "label": "خرید به ارز", "column": "Buy_Dollar", "kind": "number", "required": False},
    {"key": "tax_id", "label": "شناسه کالا/خدمت", "column": "A_codeIdTax", "kind": "text", "required": False},
    # --- specs tab «مشخصات فني» (manufacturer is stored in A_Country!) ---
    {"key": "manufacturer", "label": "سازنده", "column": "A_Country", "kind": "text", "required": False},
    {"key": "model", "label": "مدل", "column": "Model", "kind": "text", "required": False},
    {"key": "place", "label": "مکان", "column": "Place", "kind": "text", "required": False},
    {"key": "finish_date", "label": "تاریخ انقضا", "column": "Finish_Date", "kind": "date", "required": False},
    {"key": "description", "label": "توضیحات", "column": "Attribute", "kind": "text", "required": False},
    # --- carton tab «مشخصات تنظيمي» ---
    {"key": "karton_code", "label": "کد کارتن", "column": "Karton_Code", "kind": "text", "required": False},
    {"key": "karton_count", "label": "تعداد در هر کارتن", "column": "Karton", "kind": "number", "required": False},
    {"key": "karton_sell_price", "label": "قیمت فروش کارتن", "column": "KartonSelPrice", "kind": "money", "required": False},
    {"key": "karton_stock", "label": "موجودی کارتن", "column": "Exist2", "kind": "number", "required": False},
    {"key": "serial_usage", "label": "استفاده اجباری از سریال", "column": "SerialUsage", "kind": "bool", "required": False},
    # --- transport tab «هزينه حمل» ---
    {"key": "include_hazhaml", "label": "هزینه حمل دارد", "column": "Include_HazHaml", "kind": "bool", "required": False},
    {"key": "transport_amount", "label": "مبلغ هزینه حمل", "column": "PricePay", "kind": "money", "required": False},
    # TypePay value for «ریالی» was never observed in the field tests — only
    # «درصدی» (= 0) is confirmed, so it is the only explicit option offered.
    {"key": "transport_method", "label": "روش محاسبه هزینه حمل", "column": "TypePay", "kind": "select",
     "required": False, "options": [["", "پیش‌فرض"], ["0", "درصدی"]]},
    # HazArtSelect: only «بصورت کلی» (= 1) was observed; other radios untested.
    {"key": "haz_select", "label": "محاسبه در فاکتور", "column": "HazArtSelect", "kind": "select",
     "required": False, "options": [["", "پیش‌فرض"], ["1", "بصورت کلی"]]},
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

# Defaults verified in the field tests (new-record pattern, map §7/§14-2).
DEFAULTS = {
    "levy": 10,
    "scot": 0,
    "buy_price": 0,
    "min_price": 0,
    "max_price": 0,
    "min_qty": 0,
    "max_qty": 0,
    "is_active": True,
}

# Column lengths from ARTICLE schema (map2 §14-5) — validation warnings only;
# db.py truncates the varchar(50) columns so an over-long value never fails SQL.
COLUMN_MAXLEN = {
    "model": 50,          # Model varchar(50)
    "place": 50,          # Place varchar(50)
    "manufacturer": 50,   # A_Country varchar(50)
    "karton_code": 50,    # Karton_Code varchar(50)
    "tax_id": 50,         # A_codeIdTax nvarchar(50)
    "name": 255,          # A_Name varchar(255)
    "code": 50,           # A_Code_C varchar(50)
}

_PERSIAN_RE = re.compile(r"[\u0600-\u06FF]")


def has_persian(text: str) -> bool:
    return bool(_PERSIAN_RE.search(str(text or "")))


def blank_product() -> dict:
    product = {f["key"]: None for f in FIELDS}
    product["unit_name"] = None
    product["is_active"] = True
    return product


def apply_defaults(product: dict) -> dict:
    """Return a copy with safe defaults filled (only for empty optional fields)."""
    out = dict(product)
    for key, value in DEFAULTS.items():
        if out.get(key) is None:
            out[key] = value
    return out


def suggested_sell_price(product: dict) -> int | None:
    """Holoo's own auto-calc (map2 §3): EndBuy_Price x (1 + DarsadForush/100).

    Observed in the form test: last-buy 45000 with درصد فروش 15 produced
    sell price 51750 automatically.  Used only when the user gave no explicit
    sell price but gave آخرین قیمت خرید + درصد فروش.
    """
    if product.get("sell_price") is not None:
        return None
    last = product.get("last_buy_price")
    darsad = product.get("darsad_forush")
    if last is None or darsad is None:
        return None
    return int(round(last * (1 + darsad / 100)))


def missing_required(product: dict, units: list[dict] | None = None) -> list[str]:
    """Keys still needed before the product may be registered.

    name / display-code always required.  Sell price is required unless it
    can be auto-computed by Holoo's formula (see suggested_sell_price).
    Unit must be chosen explicitly (a spoken name that exists in UNIT, or a
    unit_code) — the assistant asks instead of silently assuming «عدد».
    """
    missing = []
    for f in FIELDS:
        if not f["required"]:
            continue
        if f["key"] == "sell_price" and suggested_sell_price(product) is not None:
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
    """Human warnings/info shown before registration (never blocks by itself)."""
    warnings: list[str] = []
    # Other7..Other10 are varchar(4000) in Holoo: Persian text may be destroyed
    # (stored as ?????) when written through the form; Other1..Other6 are
    # nvarchar and safe.  Place (varchar) kept Persian in the field test.
    bad_specs = [
        f"مشخصات فنی {i}"
        for i in range(7, 11)
        if has_persian(str(product.get(f"spec{i}") or ""))
    ]
    if bad_specs:
        warnings.append(
            "هشدار: «" + "، ".join(bad_specs) + "» فارسی است ولی ستون‌های Other7 تا Other10 در هلو varchar "
            "هستند و فارسی در آن‌ها ممکن است به «؟» تبدیل شود. بهتر است انگلیسی بنویسی یا این مشخصات را به "
            "Other1 تا Other6 منتقل کنی."
        )
    suggested = suggested_sell_price(product)
    if suggested is not None:
        warnings.append(
            f"قیمت فروش ندادی؛ طبق فرمول خود هلو (آخرین قیمت خرید × (۱+درصد فروش)) "
            f"مبلغ {suggested:,} محاسبه و ثبت می‌شود."
        )
    buy, sell = product.get("buy_price"), product.get("sell_price")
    if buy is not None and sell is not None and sell < buy:
        warnings.append("توجه: قیمت فروش کمتر از قیمت خرید ثابت است.")
    lo, hi = product.get("min_price"), product.get("max_price")
    if lo and hi and lo > hi:
        warnings.append("توجه: حداقل فروش از حداکثر فروش بزرگ‌تر است.")
    if sell is not None and lo and sell < lo:
        warnings.append("توجه: قیمت فروش پایین‌تر از حداقل فروش است.")
    if sell is not None and hi and sell > hi:
        warnings.append("توجه: قیمت فروش بالاتر از حداکثر فروش است.")
    if product.get("include_hazhaml") and product.get("transport_amount") \
            and not product.get("transport_method"):
        warnings.append("توجه: روش محاسبه هزینه حمل (درصدی/ریالی) را مشخص نکردی؛ پیش‌فرض هلو ثبت می‌شود.")
    for key, limit in COLUMN_MAXLEN.items():
        value = product.get(key)
        if isinstance(value, str) and len(value) > limit:
            warnings.append(f"توجه: «{FIELD_BY_KEY[key]['label']}» طولانی‌تر از {limit} کاراکتر است و تا {limit} کاراکتر کوتاه می‌شود.")
    return warnings
