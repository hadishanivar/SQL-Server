import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ai_parser
from product_fields import missing_required, suggested_sell_price, warnings_for


class JalaliTests(unittest.TestCase):
    def test_anchors(self):
        cases = {
            (1399, 1, 1): "2020-03-20",
            (1403, 1, 1): "2024-03-20",
            (1403, 12, 30): "2025-03-20",   # 1403 is a leap year
            (1404, 1, 1): "2025-03-21",
            (1404, 12, 29): "2026-03-20",
            (1405, 1, 1): "2026-03-21",
        }
        for jalali, gregorian in cases.items():
            with self.subTest(jalali=jalali):
                self.assertEqual(str(ai_parser.jalali_to_gregorian(*jalali)), gregorian)

    def test_parse_date_converts_jalali(self):
        self.assertEqual(ai_parser.parse_date("انقضا 1405/06/15"), "2026-09-06")
        self.assertEqual(ai_parser.parse_date("2026-12-28"), "2026-12-28")


class AmountTests(unittest.TestCase):
    def test_persian_digits_and_words(self):
        self.assertEqual(ai_parser.find_amount("فروش شصت و پنج هزار", ["فروش"]), 65000)
        self.assertEqual(ai_parser.find_amount("خرید پنجاه هزار", ["خرید"]), 50000)
        self.assertEqual(ai_parser.find_amount("فروش ۶۵ هزار", ["فروش"]), 65000)
        self.assertEqual(ai_parser.find_amount("فروش 65000 تومان", ["فروش"]), 65000)
        self.assertEqual(ai_parser.find_amount("قیمت دو میلیون", ["قیمت"]), 2_000_000)
        self.assertEqual(ai_parser.find_amount("فروش یک میلیون و پانصد هزار", ["فروش"]), 1_500_000)

    def test_min_max_not_stolen_by_generic_sell(self):
        updates = ai_parser.extract_local(
            "حداقل فروش ۶۰ هزار حداکثر فروش ۷۰ هزار فروش ۶۵ هزار", {})
        self.assertEqual(updates["min_price"], 60000)
        self.assertEqual(updates["max_price"], 70000)
        self.assertEqual(updates["sell_price"], 65000)


class ExtractTests(unittest.TestCase):
    def test_full_sentence(self):
        updates = ai_parser.extract_local(
            "خودکار نوک مدادی، خرید پنجاه هزار، فروش شصت و پنج هزار، واحد عدد، کدش 0101004", {})
        self.assertEqual(updates["name"], "خودکار نوک مدادی")
        self.assertEqual(updates["buy_price"], 50000)
        self.assertEqual(updates["sell_price"], 65000)
        self.assertEqual(updates["unit_name"], "عدد")
        self.assertEqual(updates["code"], "0101004")  # leading zero kept

    def test_manufacturer_model_place(self):
        updates = ai_parser.extract_local(
            "فروش ۶۵ هزار واحد بسته مدلش Pen III 600 سازنده TNC انبار مرکزی مالیات ۱۰", {})
        self.assertEqual(updates["model"], "Pen III 600")
        self.assertEqual(updates["manufacturer"], "TNC")  # -> A_Country in db.py
        self.assertEqual(updates["place"], "مرکزی")
        self.assertEqual(updates["levy"], 10)
        self.assertEqual(updates["unit_name"], "بسته")

    def test_specs_block_in_order(self):
        updates = ai_parser.extract_local(
            "مشخصات فنی: سفید، پلاستیک، متوسط، ایران", {})
        self.assertEqual(updates["spec1"], "سفید")
        self.assertEqual(updates["spec2"], "پلاستیک")
        self.assertEqual(updates["spec3"], "متوسط")
        self.assertEqual(updates["spec4"], "ایران")

    def test_specs_labels_stripped(self):
        updates = ai_parser.extract_local(
            "مشخصات فنی: رنگ سفید، جنس پلاستیک", {})
        self.assertEqual(updates["spec1"], "سفید")
        self.assertEqual(updates["spec2"], "پلاستیک")

    def test_expected_specs(self):
        updates = ai_parser.extract_local("سفید، پلاستیک", {"name": "x"}, expected="specs")
        self.assertEqual(updates["spec1"], "سفید")
        self.assertEqual(updates["spec2"], "پلاستیک")

    def test_wizard_fallback(self):
        self.assertEqual(ai_parser.extract_local("خودکار", {}, expected="name")["name"], "خودکار")
        self.assertEqual(
            ai_parser.extract_local("شصت و پنج هزار", {"name": "x"}, expected="sell_price")["sell_price"],
            65000)
        self.assertEqual(
            ai_parser.extract_local("0101004", {"name": "x"}, expected="code")["code"], "0101004")

    def test_expiry_jalali(self):
        updates = ai_parser.extract_local("تاریخ انقضا ۱۴۰۵/۰۶/۱۵", {})
        self.assertEqual(updates["finish_date"], "2026-09-06")

    def test_clean_updates_drops_unknown_and_coerces(self):
        cleaned = ai_parser.clean_updates(
            {"sell_price": "۶۵٬۰۰۰", "evil": "x", "levy": "۱۰", "name": "  قلم  "})
        self.assertEqual(cleaned, {"sell_price": 65000, "levy": 10, "name": "قلم"})


class IntentAndDraftTests(unittest.TestCase):
    def test_intents(self):
        self.assertEqual(ai_parser.detect_intent("ثبت کن")[0], "confirm")
        self.assertEqual(ai_parser.detect_intent("بله")[0], "confirm")
        self.assertEqual(ai_parser.detect_intent("از اول شروع کن")[0], "reset")
        self.assertEqual(ai_parser.detect_intent("کد بده")[0], "code_suggestion")
        kind, q = ai_parser.detect_intent("جستجو خودکار")
        self.assertEqual(kind, "search")
        self.assertEqual(q, "خودکار")
        self.assertEqual(ai_parser.detect_intent("سلام")[0], "greeting")

    def test_missing_and_unit_default(self):
        units = [{"code": 1, "name": "عدد"}, {"code": 2, "name": "بسته"}]
        product = {"name": "قلم", "code": "0101", "sell_price": 5000}
        # Unit is asked explicitly — never silently assumed to be عدد.
        self.assertIn("unit_code", missing_required(product, units))
        self.assertIn("unit_code", missing_required(product, []))
        product["unit_name"] = "بسته"
        self.assertNotIn("unit_code", missing_required(product, units))  # exists in UNIT -> db layer resolves it
        product["unit_name"] = "ناموجود"
        self.assertIn("unit_code", missing_required(product, units))

    def test_warning_persian_in_varchar_specs(self):
        product = {"name": "x", "sell_price": 10, "spec7": "قرمز", "spec1": "سفید"}
        warns = warnings_for(product)
        self.assertTrue(any("Other7" in w for w in warns))
        self.assertFalse(any("Other1" in w and "فارسی" in w for w in warns[0:1] if "Other1 تا" not in w))

    def test_local_engine_by_default(self):
        os.environ.pop("HOLOO_AI_API_KEY", None)
        os.environ.pop("OPENAI_API_KEY", None)
        updates, engine, action = ai_parser.extract("فروش ۶۵ هزار", {})
        self.assertEqual(engine, "local")
        self.assertIsNone(action)
        self.assertEqual(updates["sell_price"], 65000)


class V2FieldTests(unittest.TestCase):
    """Fields corrected/confirmed by holoo-product-fields-db-map-2.md."""

    def test_financial_tab_fields(self):
        updates = ai_parser.extract_local(
            "فروش ۶۵۰۰۰، درصد فروش ۱۵، درصد واسطه ۵، میانگین قیمت خرید ۵۵۰۰۰، "
            "آخرین قیمت خرید ۴۵۰۰۰، فروش به ارز ۳، خرید به ارز ۲، شناسه کالا TAX-1099", {})
        self.assertEqual(updates["sell_price"], 65000)       # not stolen by ارز/درصد phrases
        self.assertEqual(updates["darsad_forush"], 15)
        self.assertEqual(updates["darsad_porsant"], 5)
        self.assertEqual(updates["avg_buy_price"], 55000)
        self.assertEqual(updates["last_buy_price"], 45000)
        self.assertEqual(updates["sell_dollar"], 3)
        self.assertEqual(updates["buy_dollar"], 2)
        self.assertEqual(updates["tax_id"], "TAX-1099")
        self.assertNotEqual(updates.get("buy_price"), 55000)  # میانگین is not fixed buy

    def test_carton_serial_transport_active(self):
        updates = ai_parser.extract_local(
            "تعداد در هر کارتن ۱۲، قیمت فروش کارتن ۳۸۰۰۰، موجودی کارتن ۱۵، "
            "با سریال، هزینه حمل ۵۰۰۰، بصورت کلی، کالا فعال نباشه", {})
        self.assertEqual(updates["karton_count"], 12)
        self.assertEqual(updates["karton_sell_price"], 38000)
        self.assertEqual(updates["karton_stock"], 15)
        self.assertIs(updates["serial_usage"], True)
        self.assertIs(updates["include_hazhaml"], True)
        self.assertEqual(updates["transport_amount"], 5000)
        self.assertEqual(updates["haz_select"], "1")
        self.assertIs(updates["is_active"], False)
        self.assertNotIn("sell_price", updates)  # قیمت کارتن is not the sell price

    def test_suggested_sell_price(self):
        product = {"last_buy_price": 45000, "darsad_forush": 15}
        self.assertEqual(suggested_sell_price(product), 51750)
        updates = ai_parser.extract_local(
            "آخرین قیمت خرید ۴۵۰۰۰، درصد فروش ۱۵، قیمت فروش رو خودکار حساب کن", {})
        self.assertEqual(updates["sell_price"], 51750)
        # ...and a computable sell price satisfies the requirement
        draft = {"name": "x", "code": "0101", "last_buy_price": 45000,
                 "darsad_forush": 15, "unit_code": 1}
        self.assertNotIn("sell_price", missing_required(draft, [{"code": 1, "name": "عدد"}]))

    def test_register_instruction_with_specs_in_one_message(self):
        updates = ai_parser.extract_local(
            "بیا این کالا را با این مشخصات ثبت کن: قلم، کدش 0101006، فروش ۱۰ هزار، واحد عدد", {})
        self.assertEqual(updates["name"], "قلم")
        self.assertEqual(updates["code"], "0101006")
        self.assertEqual(updates["sell_price"], 10000)
        self.assertEqual(updates["unit_name"], "عدد")
        self.assertEqual(ai_parser.detect_intent("بیا این کالا را ثبت کن")[0], "confirm")

    def test_delete_intent(self):
        kind, q = ai_parser.detect_intent("حذف کالا 0101003")
        self.assertEqual(kind, "delete")
        self.assertEqual(q, "0101003")
        kind, q = ai_parser.detect_intent("حذف کن")
        self.assertEqual(kind, "delete")
        self.assertIsNone(q)

    def test_clean_bool_and_select(self):
        cleaned = ai_parser.clean_updates({
            "is_active": "غیرفعال", "transport_method": "0",
            "haz_select": "9", "serial_usage": True,
        })
        self.assertIs(cleaned["is_active"], False)
        self.assertEqual(cleaned["transport_method"], "0")
        self.assertNotIn("haz_select", cleaned)  # unobserved value rejected
        self.assertIs(cleaned["serial_usage"], True)
