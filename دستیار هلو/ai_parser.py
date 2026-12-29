"""Chat/voice understanding for «دستیار هلو» — product registration.

Two engines, same output contract (a dict of product-field updates):

1. **Local Persian parser** (default, offline, no API key): understands
   dictated/typed Persian sentences such as
   «خودکار نوک مدادی، خرید پنجاه هزار، فروش شصت و پنج هزار، واحد عدد»
   including Persian digits and number words («شصت و پنج هزار» = 65000).
2. **Optional cloud LLM** (OpenAI-compatible chat-completions API) when
   HOLOO_AI_API_KEY / OPENAI_API_KEY is set in the environment.  The model
   is asked to return only a JSON object with field updates; the result is
   validated against the allowed field list before use.  Any failure falls
   back to the local parser.

The parser never writes to the database — it only returns updates for the
draft product.  Registration happens in app.py after explicit confirmation.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import date

from product_fields import ALLOWED_KEYS, COLUMN_MAXLEN, FIELDS, FIELD_BY_KEY, suggested_sell_price
from product_instructions import INSTRUCTIONS_TEXT

# --------------------------------------------------------------------------
# Text normalisation / Persian numbers
# --------------------------------------------------------------------------
_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_FA_OUT = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")


def fa_digits(value) -> str:
    return str(value).translate(_FA_OUT)


def format_money_fa(value) -> str:
    try:
        return fa_digits(f"{int(value):,}")
    except (TypeError, ValueError):
        return str(value)


def normalize(text: str) -> str:
    text = str(text or "")
    text = text.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    text = (text.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
            .replace("أ", "ا").replace("إ", "ا").replace("ؤ", "و").replace("ۀ", "ه"))
    return text.translate(_FA_DIGITS)


ONES = {"صفر": 0, "یک": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "شش": 6,
        "هفت": 7, "هشت": 8, "نه": 9, "ده": 10, "یازده": 11, "دوازده": 12,
        "سیزده": 13, "چهارده": 14, "پانزده": 15, "شانزده": 16, "هفده": 17,
        "هجده": 18, "نوزده": 19}
TENS = {"بیست": 20, "سی": 30, "چهل": 40, "پنجاه": 50, "شصت": 60,
        "هفتاد": 70, "هشتاد": 80, "نود": 90}
HUNDREDS = {"صد": 100, "دویست": 200, "سیصد": 300, "چهارصد": 400, "پانصد": 500,
            "ششصد": 600, "هفتصد": 700, "هشتصد": 800, "نهصد": 900}
SCALES = {"هزار": 1_000, "میلیون": 1_000_000}
NUMBER_WORDS = set(ONES) | set(TENS) | set(HUNDREDS) | set(SCALES)
_FILLERS = {"و", "را", "رو", "است", "باشه", "باشد", "بکن", "کن", "بشه", "بشود",
            "میشه", "می‌شه", "هست", "معادل", "برابر", "با", "به", "تومان", "ریال",
            "در", "هر", "عدد", "قیمت", ":", "=", "را"}


def _parse_word_number(tokens: list[str]) -> int | None:
    """[شصت, پنج, هزار] -> 65000; [یک, میلیون, پانصد, هزار] -> 1500000."""
    if not tokens:
        return None
    total = 0
    current = 0
    seen = False
    for tok in tokens:
        if tok in ONES:
            current += ONES[tok]
        elif tok in TENS:
            current += TENS[tok]
        elif tok in HUNDREDS:
            current += HUNDREDS[tok]
        elif tok in SCALES:
            if current == 0 and total == 0:
                current = 1  # bare «هزار» means 1000
            total += current * SCALES[tok]
            current = 0
        else:
            return None
        seen = True
    return (total + current) if seen else None


def _amount_at_start(fragment: str) -> int | None:
    """First amount (digits or Persian number words) after filler words."""
    fragment = fragment.strip(" :=،؛:.-")
    if not fragment:
        return None
    tokens = [t.strip("،؛:.-") for t in fragment.split()]
    i = 0
    while i < len(tokens) and tokens[i] in _FILLERS:
        i += 1
    if i >= len(tokens):
        return None
    m = re.fullmatch(r"(\d[\d,]*)(هزار|میلیون)?", tokens[i])
    if m:
        value = int(m.group(1).replace(",", ""))
        scale_word = m.group(2)
        if not scale_word and i + 1 < len(tokens) and tokens[i + 1] in SCALES:
            scale_word = tokens[i + 1]
        if scale_word:
            value *= SCALES[scale_word]
        return value
    run = []
    while i < len(tokens) and (tokens[i] in NUMBER_WORDS or tokens[i] == "و"):
        run.append(tokens[i])
        i += 1
    return _parse_word_number([t for t in run if t != "و"])


_AMOUNT_ANYWHERE_DIGITS = re.compile(r"\d[\d,]*\s*(هزار|میلیون)?")


def find_amount(text: str, keywords: list[str], skip_prefixes: tuple[str, ...] = ()) -> int | None:
    """Amount following any keyword (first match wins).

    ``skip_prefixes`` marks longer field names that merely contain the
    keyword («فروش کارتن» must not be read as the generic sell price,
    «خرید به ارز» must not be read as the buy price): occurrences preceded
    by, or immediately followed by, such a phrase are skipped.
    """
    for kw in keywords:
        start = 0
        while True:
            idx = text.find(kw, start)
            if idx < 0:
                break
            before = text[max(0, idx - 14):idx]
            after = text[idx + len(kw): idx + len(kw) + 16].lstrip()
            if any(p in before for p in skip_prefixes) or \
                    any(after.startswith(p) for p in skip_prefixes):
                start = idx + len(kw)
                continue
            value = _amount_at_start(text[idx + len(kw): idx + len(kw) + 60])
            if value is not None:
                return value
            start = idx + len(kw)
    return None


def parse_any_amount(text: str) -> int | None:
    """First amount anywhere (digits+scale or number words)."""
    m = re.search(r"\d[\d,]*\s*(هزار|میلیون)?", text)
    if m:
        value = int(m.group(0).replace(",", "").replace("هزار", "").replace("میلیون", "").strip() or 0)
        if "میلیون" in m.group(0):
            value *= 1_000_000
        elif "هزار" in m.group(0):
            value *= 1_000
        return value
    tokens = [t.strip("،؛:.-") for t in text.split()]
    for i, tok in enumerate(tokens):
        if tok in NUMBER_WORDS:
            run = []
            j = i
            while j < len(tokens) and (tokens[j] in NUMBER_WORDS or tokens[j] == "و"):
                run.append(tokens[j])
                j += 1
            value = _parse_word_number([t for t in run if t != "و"])
            if value:
                return value
    return None


# --------------------------------------------------------------------------
# Jalali -> Gregorian (jalaali breaks algorithm; anchors tested in tests)
# --------------------------------------------------------------------------
def _div(a, b):
    return int(a / b) if (a < 0) != (b < 0) and a % b else a // b


def _mod(a, b):
    return a - _div(a, b) * b


def _jal_cal(jy: int):
    breaks = [-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210,
              1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178]
    gy = jy + 621
    leap_j = -14
    jp = breaks[0]
    jump = 0
    for jm in breaks[1:]:
        jump = jm - jp
        if jy < jm:
            break
        leap_j += _div(jump, 33) * 8 + _div(_mod(jump, 33) + 3, 4)
        jp = jm
    n = jy - jp
    leap_j += _div(n, 33) * 8 + _div(_mod(n, 33) + 3, 4)
    if _mod(jump, 33) == 4 and jump - n == 4:
        leap_j += 1
    # -162: epoch correction so march lands on the real Nowruz day
    # (verified against 1395-1406 anchors in tests: 1403-01-01 = 2024-03-20).
    leap_g = _div(gy, 4) - _div((_div(gy, 100) + 1) * 3, 4) + 19 - 162
    march = 20 + leap_j - leap_g
    # leap of the *current* Jalali year (0 = leap year itself)
    leap = 0
    if jump - n < 6:
        n = n - jump + _div(jump + 4, 33) * 33
    leap = _mod(_mod(n + 1, 33) - 1, 4)
    if leap == 4:
        leap = 0
    return {"leap": leap, "gy": gy, "march": march}


def _g2d(gy, gm, gd):
    d = (_div((gy + _div(gm - 8, 6) + 100100) * 1461, 4)
         + _div(153 * _mod(gm + 9, 12) + 2, 5)
         + gd - 34840408)
    return d - _div(_div(gy + 100100 + _div(gm - 8, 6), 100) * 3, 4) + 752


def _d2g(jdn):
    j = 4 * jdn + 139361631
    j += _div(_div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908
    i = _div(_mod(j, 1461), 4) * 5 + 308
    gd = _div(_mod(i, 153), 5) + 1
    gm = _mod(_div(i, 153), 12) + 1
    gy = _div(j, 1461) - 100100 + _div(8 - gm, 6)
    return gy, gm, gd


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    r = _jal_cal(jy)
    jdn = _g2d(r["gy"], 3, r["march"]) + (jm - 1) * 31 - _div(jm, 7) * (jm - 7) + jd - 1
    gy, gm, gd = _d2g(jdn)
    return date(gy, gm, gd)


def parse_date(text: str) -> str | None:
    """Find YYYY/MM/DD in text; years < 2000 are Jalali and converted."""
    m = re.search(r"(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})", text)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        if y < 2000:
            result = jalali_to_gregorian(y, mo, d)
        else:
            result = date(y, mo, d)
    except (ValueError, OverflowError):
        return None
    return result.isoformat()


# --------------------------------------------------------------------------
# Field extraction (local parser)
# --------------------------------------------------------------------------
UNIT_WORDS = ["عدد", "بسته", "کارتن", "جعبه", "کیلوگرم", "کیلو", "گرم", "متر",
              "لیتر", "دست", "قلم", "پاکت", "شیشه", "بطری", "رول", "ورق", "دانه", "سینی"]
SPEC_LABELS = ["رنگش", "رنگ", "جنسش", "جنس", "اندازه‌اش", "اندازه", "سایزش", "سایز",
               "ابعاد", "وزنش", "وزن", "برندش", "برند", "نوعش", "نوع", "شکلش", "شکل"]
_FIELD_TAIL = (r"(?:\s+(?:قیمت|فروش|خرید|کد|مدل|سازنده|واحد|با قیمت|به قیمت|"
               r"مالیات|عوارض|توضیح|مشخصات|انبار|مکان)\b.*)?$")


def _segment_after(text: str, keywords: list[str], max_words: int | None = None,
                   cut_at_comma: bool = True) -> str | None:
    markers = (" قیمت ", " فروش ", " خرید ", " کد ", " مدل ", " مدلش ", " سازنده ",
               " ساخت ", " واحد ", " مالیات", " عوارض", " توضیح", " مشخصات",
               " انبار ", " مکان ", " با قیمت", " به قیمت", " کد کارتن")
    for kw in keywords:
        idx = text.find(kw)
        # skip matches that are only the start of a longer word (ساختمان ≠ ساخت)
        while idx >= 0:
            after = idx + len(kw)
            if after >= len(text) or not text[after].isalpha():
                break
            idx = text.find(kw, idx + 1)
        if idx < 0:
            continue
        rest = text[idx + len(kw):].strip(" :=،؛")
        rest = re.sub(r"^(را|است|اینه|این است|عبارت است از)\s+", "", rest)
        cut = len(rest)
        if cut_at_comma:
            m = re.search(r"[،؛;]", rest)
            if m:
                cut = min(cut, m.start())
        for marker in markers:
            pos = rest.find(marker)
            if 0 <= pos < cut:
                cut = pos
        rest = rest[:cut].strip(" ،؛:-")
        if max_words:
            rest = " ".join(rest.split()[:max_words])
        if rest:
            return rest
    return None


def _clean_spec(segment: str) -> str:
    segment = segment.strip(" ،؛:-")
    segment = re.sub(r"^(اینها|اینها رو|مشخصات فنی|مشخصات)\s*(را|:)?\s*", "", segment)
    for label in SPEC_LABELS:
        segment = re.sub(rf"^{re.escape(label)}\s*(را|:|=)?\s*", "", segment)
    return segment.strip(" ،؛:-")


def parse_specs_block(text: str, start_index: int = 1) -> dict:
    """'مشخصات فنی: سفید، پلاستیک، متوسط' -> spec1.. in order."""
    idx = text.rfind("مشخصات")
    block = text[idx:] if idx >= 0 else text
    block = re.sub(r"^مشخصات[^:،؛]*[:،؛]?\s*", "", block)
    parts = [p for p in re.split(r"[،,؛;]", block) if p.strip()]
    updates = {}
    slot = start_index
    for part in parts:
        value = _clean_spec(part)
        if value and slot <= 10:
            updates[f"spec{slot}"] = value
            slot += 1
    return updates


def extract_local(text_raw: str, current: dict | None = None,
                  expected: str | None = None) -> dict:
    """Extract product-field updates from one Persian message (local rules)."""
    current = current or {}
    text = normalize(text_raw)
    updates: dict = {}

    # --- specs block (explicit, or expected after the assistant asked) ---
    if "مشخصات فنی" in text or "مشخصات فني" in text:
        start = next((i for i in range(1, 11) if not current.get(f"spec{i}")), 1)
        updates.update(parse_specs_block(text, start))
    elif expected == "specs" and not any(
            k in text for k in ("قیمت", "فروش", "خرید", "کد", "ثبت", "واحد")):
        # A bare list reply to the specs question — but never swallow a
        # price/edit sentence (e.g. «قیمت فروش رو بکن ۱۲ هزار») as a spec.
        start = next((i for i in range(1, 11) if not current.get(f"spec{i}")), 1)
        updates.update(parse_specs_block(text, start))

    # --- specific money/percent fields FIRST (generic فروش/خرید must not
    # steal amounts belonging to میانگین/آخرین خرید, ارز, درصد فروش,
    # قیمت کارتن — map2 §3) ---
    v = find_amount(text, ["میانگین قیمت خرید", "میانگین خرید", "قیمت میانگین"])
    if v is not None:
        updates["avg_buy_price"] = v
    v = find_amount(text, ["آخرین قیمت خرید", "آخرین خرید"])
    if v is not None:
        updates["last_buy_price"] = v
    v = find_amount(text, ["فروش به ارز", "قیمت فروش به ارز", "فروش ارزی"])
    if v is not None:
        updates["sell_dollar"] = v
    v = find_amount(text, ["خرید به ارز", "قیمت خرید به ارز", "خرید ارزی"])
    if v is not None:
        updates["buy_dollar"] = v
    v = find_amount(text, ["درصد فروش", "درصد فروشی", "درصدفروش"])
    if v is not None and v <= 100:
        updates["darsad_forush"] = v
    v = find_amount(text, ["درصد واسطه", "درصد پورسانت", "پورسانت"])
    if v is not None and v <= 100:
        updates["darsad_porsant"] = v
    v = find_amount(text, ["قیمت فروش کارتن", "فروش کارتن", "قیمت کارتن"])
    if v is not None:
        updates["karton_sell_price"] = v
    v = find_amount(text, ["موجودی کارتن"])
    if v is not None:
        updates["karton_stock"] = v
    v = find_amount(text, ["تعداد در هر کارتن", "در هر کارتن", "تعداد کارتن"])
    if v is not None:
        updates["karton_count"] = v
    else:
        m = re.search(r"کارتن\s*(?:را|:|=)?\s*(\d+)\s*تایی", text)
        if m:
            updates["karton_count"] = int(m.group(1))

    # --- sell/buy price bounds (min/max before generic فروش) ---
    v = find_amount(text, ["حداقل فروش", "حداقل قیمت فروش", "کمترین فروش"])
    if v is not None:
        updates["min_price"] = v
    v = find_amount(text, ["حداکثر فروش", "بیشترین فروش", "حد اکثر فروش"])
    if v is not None:
        updates["max_price"] = v
    v = find_amount(text, ["قیمت فروش", "فروشش", "فروش", "به قیمت", "با قیمت"],
                    skip_prefixes=("حداقل", "حداکثر", "بیشترین", "کمترین",
                                   "درصد", "به ارز", "کارتن", "میانگین", "آخرین"))
    if v is not None:
        updates["sell_price"] = v
    v = find_amount(text, ["قیمت خرید", "خریدش", "خرید", "به خرید", "خرید ثابت"],
                    skip_prefixes=("میانگین", "آخرین", "به ارز", "درصد", "کارتن"))
    if v is not None:
        updates["buy_price"] = v

    # --- auto sell price request («قیمت فروش رو خودکار حساب کن») ---
    if "خودکار" in text and "فروش" in text and "sell_price" not in updates:
        suggested = suggested_sell_price({**current, **updates})
        if suggested is not None:
            updates["sell_price"] = suggested

    # --- percent fields ---
    v = find_amount(text, ["مالیات", "لیوی"])
    if v is not None and v <= 100:
        updates["levy"] = v
    v = find_amount(text, ["عوارض"])
    if v is not None and v <= 100:
        updates["scot"] = v

    # --- tax id (شناسه کالا/خدمت -> A_codeIdTax; must contain a digit) ---
    m = re.search(r"شناسه(?: کالا| خدمت| کالا/خدمت)?\s*(?:را|:|=)?\s*([A-Za-z0-9_-]*\d[A-Za-z0-9_-]*)", text)
    if m:
        updates["tax_id"] = m.group(1)

    # --- carton stock / initial stock quantity ---
    if "karton_stock" not in updates:
        m = re.search(r"(?:تعداد|موجودی)\s*(?:اولیه\s*)?(?:را|:|=)?\s*(\d+)", text)
        if m and "کارتن" not in text[max(0, m.start() - 12): m.end() + 12] \
                and "قیمت" not in text[max(0, m.start() - 16): m.start()]:
            updates["stock_qty"] = int(m.group(1))

    # --- serial usage ---
    if any(p in text for p in ("بدون سریال", "سریال نمی")):
        updates["serial_usage"] = False
    elif any(p in text for p in ("سریال اجباری", "اجباری از سریال", "با سریال")):
        updates["serial_usage"] = True

    # --- transport cost (هزینه حمل) ---
    if "حمل" in text:
        if any(p in text for p in ("بدون هزینه حمل", "هزینه حمل نمی", "حمل نمیخوام", "حمل نمی خواهم")):
            updates["include_hazhaml"] = False
        else:
            v = find_amount(text, ["مبلغ هزینه حمل", "هزینه حمل", "حمل"])
            if v is not None:
                updates["transport_amount"] = v
                updates["include_hazhaml"] = True
            if "درصدی" in text:
                updates["transport_method"] = "0"  # TypePay=0 confirmed in tests
                updates["include_hazhaml"] = True
            if "بصورت کلی" in text or "به صورت کلی" in text:
                updates["haz_select"] = "1"  # HazArtSelect=1 confirmed in tests
                updates["include_hazhaml"] = True

    # --- active flag (green/red switch in Holoo = IsActive) ---
    if re.search(r"غیرفعال|فعال نباشه|فعالش نکن", text):
        updates["is_active"] = False
    elif re.search(r"فعالش کن|کالا فعال|فعال باشد", text):
        updates["is_active"] = True

    # --- code ---
    m = re.search(r"کد(?:\s*(?:کالا|ش|آن|کارتن))?\s*(?:را|:|=)?\s*([A-Za-z0-9_-]{2,})", text)
    if m and "کارتن" not in text[max(0, m.start() - 2):m.start() + 12]:
        updates["code"] = m.group(1)

    # --- karton code ---
    if "کارتون" in text:
        m = re.search(r"کد کارتن\s*(?:را|:|=)?\s*([A-Za-z0-9_-]{2,})", text) \
            or re.search(r"کارتن\s*(?:را|:|=)?\s*([A-Za-z]{1,4}\d[A-Za-z0-9_-]*)", text)
        if m:
            updates["karton_code"] = m.group(1)

    # --- model / manufacturer / place ---
    seg = _segment_after(text, ["مدلش", "مدل"])
    if seg:
        # Model may be a latin multi-word value («Pen III 600»); if the
        # segment also contains a following price phrase it was cut above.
        updates["model"] = seg if re.search(r"[A-Za-z]", seg) else " ".join(seg.split()[:3])
    seg = _segment_after(text, ["سازنده اش", "سازنده‌اش", "سازنده", "تولید کننده", "ساخت", "برند", "شرکت"])
    if seg:
        updates["manufacturer"] = " ".join(seg.split()[:4])
    seg = _segment_after(text, ["مکانش", "مکان", "محل نگهداری", "انبارش", "انبار"])
    if seg and "موجودی" not in seg:
        updates["place"] = " ".join(seg.split()[:4])

    # --- quantities (حداقل/حداکثر موجودی — distinct from prices) ---
    if "موجودی" in text or "مقدار" in text:
        m = re.search(r"حداقل[^0-9]*(\d+)", text)
        if m:
            updates["min_qty"] = int(m.group(1))
        m = re.search(r"حداکثر[^0-9]*(\d+)", text)
        if m:
            updates["max_qty"] = int(m.group(1))

    # --- description ---
    seg = _segment_after(text, ["توضیحاتش", "توضیحات", "توضیحش", "توضیح"], cut_at_comma=False)
    if seg:
        updates["description"] = seg

    # --- expiry date ---
    if any(k in text for k in ("انقضا", "تاریخ مصرف", "تاریخ")) or expected == "finish_date":
        d = parse_date(text)
        if d:
            updates["finish_date"] = d

    # --- unit ---
    unit_name = None
    if "واحد" in text:
        seg = _segment_after(text, ["واحدش", "واحد آن", "واحد کالا", "واحد"])
        if seg:
            seg = seg.replace("است", "").strip()
            for u in UNIT_WORDS:
                if seg.startswith(u) or u in seg.split()[:2]:
                    unit_name = u
                    break
            if unit_name is None and seg:
                unit_name = " ".join(seg.split()[:2])
    if unit_name is None:
        for u in UNIT_WORDS:
            if re.search(rf"\b{u}\b", text) and ("واحد" in text or expected == "unit_code"):
                unit_name = u
                break
    if unit_name:
        updates["unit_name"] = unit_name

    # --- name ---
    seg = _segment_after(text, ["ثبتش کن", "ثبت کن", "به نام کالا", "به نام محصول", "به نام", "نام کالا", "اسم کالا", "نامش", "اسمش", "نام", "اسم"])
    if seg:
        seg = re.sub(r"\s*(را|است)$", "", seg).strip()
        if seg and len(seg) <= 12:
            updates["name"] = " ".join(seg.split()[:8])
    if "name" not in updates and not current.get("name"):
        m = re.search(r"ثبت\s+(?:کن\s+)?(?:کالای\s+جدید|کالا|محصول)?\s*([^،؛\n]+?)(?:\s+(?:با|به)\s+قیمت|\s*$)", text)
        if m:
            candidate = m.group(1).strip(" ،؛:")
            candidate = re.sub(r"^(را|یک|یه)\s+", "", candidate)
            if candidate and candidate not in ("کالا", "محصول", "کن") and len(candidate.split()) <= 8 \
                    and not re.search(r"\d", candidate):
                updates["name"] = candidate

    # --- free-form first segment as name («خودکار نوک مدادی، خرید …، فروش …») ---
    if not updates.get("name") and not current.get("name") and expected not in ("sell_price", "unit_code", "code"):
        first = re.split(r"[،؛;]", text)[0]
        first = re.split(r"\s+(?:خرید|فروش|با قیمت|به قیمت|کدش|کد کالا|کد)(?:\s|:|$)", first)[0]
        cand = first.strip(" :=-")
        cand = re.sub(r"^(کالای جدید|محصول جدید|یه کالای جدید|یک کالای جدید|کالا|محصول|ثبت کن|ثبت)\s*[:\-]?\s*", "", cand)
        cand = re.sub(r"\s*(را\s*)?(ثبت کن|ثبتش کن|ثبتش|ثبت).*$", "", cand)
        cand = re.sub(r"^(بیا\s*)?(این کالا|کالا|این محصول|محصول)\s*(را\s*)?", "", cand)
        cand = re.sub(r"\s*(را|است)$", "", cand).strip()
        bad = ("قیمت", "فروش", "خرید", "مالیات", "عوارض", "مشخصات", "واحد")
        if (cand and 1 <= len(cand.split()) <= 7 and not re.search(r"\d", cand)
                and not any(b in cand for b in bad)
                and parse_any_amount(cand) is None
                and cand not in ("سلام", "بله", "آره", "نه")):
            updates["name"] = cand

    # --- wizard fallback: short answer to the current question ---
    words = text.strip(" ،؛:.؟").split()
    if expected and expected != "specs" and len(words) <= 8 and expected not in updates:
        clean = " ".join(words)
        clean = re.sub(r"^(آره|بله|نه|ایش|این|اون)\s+", "", clean)
        if expected == "name" and clean and not re.search(r"\d", clean) and "قیمت" not in clean:
            updates.setdefault("name", clean)
        elif expected == "code" and re.fullmatch(r"[A-Za-z0-9_-]{2,}", clean):
            updates.setdefault("code", clean)
        elif expected == "sell_price":
            amount = parse_any_amount(clean)
            if amount:
                updates.setdefault("sell_price", amount)
        elif expected == "buy_price":
            amount = parse_any_amount(clean)
            if amount:
                updates.setdefault("buy_price", amount)
        elif expected == "unit_code":
            for u in UNIT_WORDS:
                if u in clean:
                    updates.setdefault("unit_name", u)
                    break
            else:
                if clean:
                    updates.setdefault("unit_name", " ".join(clean.split()[:2]))
        elif expected == "model":
            updates.setdefault("model", clean)
        elif expected == "manufacturer":
            updates.setdefault("manufacturer", clean)
        elif expected == "place":
            updates.setdefault("place", clean)
        elif expected == "finish_date":
            d = parse_date(clean)
            if d:
                updates.setdefault("finish_date", d)

    return clean_updates(updates)


def clean_updates(raw: dict, keep_none: bool = False) -> dict:
    """Validate/coerce a raw updates dict (from LLM or manual form)."""
    if not isinstance(raw, dict):
        return {}
    out = {}
    for key, value in raw.items():
        if key not in ALLOWED_KEYS:
            continue
        field = FIELD_BY_KEY.get(key)
        kind = field["kind"] if field else "text"
        if value is None or (isinstance(value, str) and not value.strip()):
            if keep_none:
                out[key] = None
            continue
        if kind == "bool":
            if isinstance(value, bool):
                out[key] = value
            elif isinstance(value, str):
                v = normalize(value).strip()
                if v in ("1", "true", "بله", "آره", "فعال", "دارد"):
                    out[key] = True
                elif v in ("0", "false", "نه", "خیر", "غیرفعال", "ندارد"):
                    out[key] = False
            elif isinstance(value, (int, float)):
                out[key] = bool(value)
            continue
        if kind == "select":
            v = str(value).strip()
            valid = {str(o[0]) for o in field.get("options", [])}
            if v in valid and v != "":
                out[key] = v
            continue
        if kind in ("money", "percent", "number") or key == "unit_code":
            digits = re.sub(r"[^0-9,\-]", "", normalize(str(value)))
            try:
                out[key] = int(digits.replace(",", "")) if digits not in ("", "-") else None
            except ValueError:
                continue
            if kind == "percent" and out[key] is not None and not (0 <= out[key] <= 100):
                continue
        elif kind == "date":
            d = parse_date(normalize(str(value))) or str(value)[:10]
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
                out[key] = d
        elif key == "code":
            out[key] = re.sub(r"\s+", "", str(value))[:50]
        else:
            text_value = str(value).strip()
            limit = COLUMN_MAXLEN.get(key, 4000)
            out[key] = text_value[:limit]
    return out


# --------------------------------------------------------------------------
# Optional cloud LLM (OpenAI-compatible)
# --------------------------------------------------------------------------
def _env_ai_config() -> dict:
    return {
        "api_key": os.environ.get("HOLOO_AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "",
        "base_url": (os.environ.get("HOLOO_AI_BASE_URL") or "https://api.openai.com/v1").rstrip("/"),
        "model": os.environ.get("HOLOO_AI_MODEL") or "gpt-4o-mini",
    }


# Runtime AI config: starts from environment, editable from the UI
# (POST /api/ai-settings).  The key is never returned to the browser.
_AI_CONFIG: dict = _env_ai_config()


def set_ai_config(api_key: str | None = None, base_url: str | None = None,
                  model: str | None = None) -> dict:
    if api_key is not None:
        _AI_CONFIG["api_key"] = str(api_key).strip()
    if base_url:
        _AI_CONFIG["base_url"] = str(base_url).strip().rstrip("/")
    if model:
        _AI_CONFIG["model"] = str(model).strip()
    return ai_status()


def reset_ai_config() -> dict:
    _AI_CONFIG.update(_env_ai_config())
    return ai_status()


def llm_configured() -> bool:
    return bool(_AI_CONFIG.get("api_key"))


def ai_status() -> dict:
    if llm_configured():
        return {"mode": "cloud", "model": _AI_CONFIG["model"],
                "baseUrl": _AI_CONFIG["base_url"], "configured": True}
    return {"mode": "local", "model": None, "configured": False,
            "hint": "پردازش محلی فارسی فعال است؛ برای هوش مصنوعی ابری از پنل «اتصال هوش مصنوعی» کلید API را وارد کنید."}


def test_ai_connection() -> dict:
    """One tiny chat-completions ping. Returns {ok, model, latencyMs|error}."""
    if not llm_configured():
        return {"ok": False, "error": "کلید API وارد نشده است؛ حالت محلی فعال است."}
    import time
    payload = {
        "model": _AI_CONFIG["model"],
        "temperature": 0,
        "max_tokens": 1,
        "messages": [{"role": "user", "content": "ping"}],
    }
    req = urllib.request.Request(
        _AI_CONFIG["base_url"] + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {_AI_CONFIG['api_key']}"},
        method="POST",
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": f"اتصال به هوش مصنوعی برقرار نشد: {exc}"}
    return {"ok": True, "model": _AI_CONFIG["model"],
            "latencyMs": int((time.monotonic() - started) * 1000)}


def extract_llm(text: str, current: dict, history: list[dict] | None = None) -> tuple[dict, str | None] | None:
    """Ask an OpenAI-compatible chat model for field updates + action.

    Returns (updates, action) where action is register|ask|search|delete|None,
    or None on any failure (caller falls back to the local parser).
    """
    api_key = _AI_CONFIG.get("api_key") or ""
    if not api_key:
        return None
    base = _AI_CONFIG["base_url"]
    model = _AI_CONFIG["model"]
    field_desc = [
        {"key": f["key"], "label": f["label"], "kind": f["kind"]}
        for f in FIELDS
    ]
    system = (
        INSTRUCTIONS_TEXT
        + "\n\nفهرست کلیدهای مجاز updates: " + json.dumps(field_desc, ensure_ascii=False)
        + ". کلید unit_name هم برای نام واحد مجاز است (مثل «عدد»، «بسته»). "
        "فقط JSON برگردان: {\"updates\": {...}, \"action\": \"register\"|\"ask\"|\"search\"|\"delete\"|null}. "
        "action فقط وقتی register است که کاربر صریحاً ثبت خواسته باشد؛ وقتی اطلاعات لازم ناقص است ask؛ "
        "جستجو search؛ حذف delete. فیلدهایی که کاربر نگفته را نیاور و اگر مطمئن نیستی چیزی را حدس نزن."
    )
    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(
                {"current_draft": current or {}, "user_message": text,
                 "recent_messages": (history or [])[-6:]}, ensure_ascii=False)},
        ],
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
    except Exception:
        return None
    content = re.sub(r"^```(?:json)?|```$", "", str(content).strip(), flags=re.M).strip()
    try:
        parsed = json.loads(content)
    except (ValueError, TypeError):
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("updates"), dict):
        raw_updates = parsed["updates"]
        action = parsed.get("action") if parsed.get("action") in ("register", "ask", "search", "delete") else None
    elif isinstance(parsed, dict):
        raw_updates, action = parsed, None
    else:
        return None
    cleaned = clean_updates(raw_updates)
    if not cleaned and action is None:
        return None
    return cleaned, action


def extract(text: str, current: dict | None = None, expected: str | None = None,
            history: list[dict] | None = None) -> tuple[dict, str, str | None]:
    """Return (updates, engine, action) — engine is 'cloud' or 'local'."""
    current = current or {}
    cloud = extract_llm(text, current, history)
    if cloud:
        cloud_updates, action = cloud
        # Local rules are still useful for specs/units the model may miss;
        # cloud wins on conflicts because it saw the full context.
        local = extract_local(text, current, expected)
        merged = {**local, **cloud_updates}
        return merged, "cloud", action
    return extract_local(text, current, expected), "local", None


# --------------------------------------------------------------------------
# Intents & assistant wording
# --------------------------------------------------------------------------
_CONFIRM = ("ثبت کن", "ثبتش کن", "ذخیره کن", "ذخیره اش کن", "درست است", "درسته",
            "تایید", "تأیید", "انجامش بده", "انجام بده", "ثبت نهایی")
_RESET = ("از اول", "شروع دوباره", "دوباره شروع", "ریست", "همه رو پاک", "پاک کن همه")


def detect_intent(text_raw: str) -> tuple[str, str | None]:
    """Return (intent, payload): confirm|cancel|reset|search|delete|greeting|code_suggestion|none."""
    text = normalize(text_raw).strip()
    stripped = text.strip(" .؟!،")
    if any(p in text for p in _RESET):
        return "reset", None
    if "کد بده" in text or "پیشنهاد بده" in text or "خودت" in text and "کد" in text:
        return "code_suggestion", None
    if "جستجو" in text or text.startswith("پیدا کن") or "پیداش کن" in text:
        query = re.sub(r"^(لطفا|لطفاً)?\s*(جستجو|پیدا کن|پیداش کن)\s+", "", text).strip(" ،؛:")
        return "search", query or None
    if "حذف" in text or ("پاک کن" in text and ("کالا" in text or "کد" in text)):
        query = re.sub(r"^.*?(?:حذف|پاک کن)\s*(?:کن\s*)?", "", text)
        query = re.sub(r"^(کالای\s*)?(کالا\s*)?(را\s*)?", "", query).strip(" ،؛:")
        return "delete", query or None
    if stripped in ("سلام", "درود", "hello", "hi") or text.startswith("سلام"):
        if len(text.split()) <= 3:
            return "greeting", None
    if any(p in text for p in ("ثبت نکن", "نمی خوام ثبت", "نمیخوام ثبت", "لغو کن", "بیخیال")):
        return "cancel", None
    if stripped in ("بله", "آره", "اره", "درست", "اوکی", "ok", "yes") or any(p in text for p in _CONFIRM):
        return "confirm", None
    return "none", None


def summary_lines(product: dict) -> list[str]:
    def show(key, money=False):
        v = product.get(key)
        if v in (None, ""):
            return "—"
        return format_money_fa(v) if money else str(v)

    unit = product.get("unit_name") or (f"کد {product['unit_code']}" if product.get("unit_code") else "—")
    lines = [
        f"نام کالا: {show('name')}",
        f"کد کالا: {show('code')}",
        f"قیمت فروش: {show('sell_price', True)}",
        f"قیمت خرید: {show('buy_price', True)}",
        f"واحد: {unit}",
    ]
    extras = []
    if product.get("is_active") is False:
        extras.append("وضعیت: غیرفعال")
    if product.get("avg_buy_price"):
        extras.append(f"میانگین قیمت خرید: {show('avg_buy_price', True)}")
    if product.get("last_buy_price"):
        extras.append(f"آخرین قیمت خرید: {show('last_buy_price', True)}")
    if product.get("darsad_forush") is not None:
        extras.append(f"درصد فروش: {fa_digits(product['darsad_forush'])}٪")
    if product.get("stock_qty"):
        extras.append(f"تعداد اولیه: {fa_digits(product['stock_qty'])}")
    if product.get("manufacturer"):
        extras.append(f"سازنده: {product['manufacturer']}")
    if product.get("model"):
        extras.append(f"مدل: {product['model']}")
    if product.get("place"):
        extras.append(f"مکان: {product['place']}")
    if product.get("tax_id"):
        extras.append(f"شناسه کالا/خدمت: {product['tax_id']}")
    if product.get("karton_code"):
        extras.append(f"کد کارتن: {product['karton_code']}")
    if product.get("karton_count"):
        extras.append(f"تعداد در هر کارتن: {fa_digits(product['karton_count'])}")
    if product.get("karton_sell_price"):
        extras.append(f"قیمت فروش کارتن: {show('karton_sell_price', True)}")
    if product.get("serial_usage"):
        extras.append("استفاده اجباری از سریال: بله")
    if product.get("include_hazhaml"):
        extras.append(f"هزینه حمل: {show('transport_amount', True)}")
    if product.get("levy") is not None:
        extras.append(f"مالیات: {fa_digits(product['levy'])}٪")
    specs = [str(product.get(f"spec{i}")) for i in range(1, 11) if product.get(f"spec{i}")]
    if specs:
        extras.append("مشخصات فنی: " + "، ".join(specs))
    if product.get("description"):
        extras.append(f"توضیحات: {product['description']}")
    lines += extras
    return lines


def next_question(product: dict, missing: list[str], units: list[dict] | None = None) -> tuple[str, str | None]:
    """(question text, expected field key for the next user reply)."""
    if "name" in missing:
        return "نام کالا چیه؟ مثلاً بنویس: خودکار نوک مدادی", "name"
    if "code" in missing:
        return ("کد کالا چنده؟ اگه کد آماده نداری بگو «کد بده» تا از دیتابیس "
                "کد بعدی رو پیشنهاد بدم."), "code"
    if "sell_price" in missing:
        return "قیمت فروش چنده؟ مثلاً: ۶۵ هزار", "sell_price"
    if "unit_code" in missing:
        if units:
            names = "، ".join(str(u.get("name")) for u in units[:10])
            return f"واحد کالا چیه؟ واحدهای موجود: {names} — یکی رو بنویس یا از فرم انتخاب کن.", "unit_code"
        return "واحد کالا چیه؟ عدد، بسته، کارتن، کیلو…؟", "unit_code"
    return "", None
