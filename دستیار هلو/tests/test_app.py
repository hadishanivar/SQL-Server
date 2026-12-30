import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ai_parser
import app as webapp
import run_app
from product_fields import blank_product

UNITS = [{"code": 1, "name": "عدد", "few": 1}, {"code": 2, "name": "بسته", "few": 1}]


def reset_state():
    webapp._state.update({
        "config": {"server": ".", "database": "Holoo1", "auth": "windows"},
        "units": list(UNITS),
        "draft": blank_product(),
        "messages": [],
        "expected": None,
        "awaiting_confirm": False,
        "asked_specs": False,
        "awaiting_delete": None,
    })


class ChatFlowTests(unittest.TestCase):
    def setUp(self):
        reset_state()
        self.client = webapp.app.test_client()

    def test_home_loads(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("دستیار هلو", res.get_data(as_text=True))

    def test_font_route_reuses_main_program_fonts(self):
        res = self.client.get("/fonts/Vazirmatn-Regular.woff2")
        self.assertEqual(res.status_code, 200)

    def test_one_sentence_then_confirm_registers(self):
        res = self.client.post("/api/chat", json={
            "message": "خودکار نوک مدادی، خرید پنجاه هزار، فروش شصت و پنج هزار، واحد عدد، کدش 0101004"})
        data = res.get_json()
        self.assertEqual(res.status_code, 200)
        self.assertTrue(data["ready"])
        self.assertEqual(data["draft"]["name"], "خودکار نوک مدادی")
        self.assertEqual(data["draft"]["sell_price"], 65000)
        self.assertEqual(data["draft"]["unit_code"], 1)
        self.assertTrue(data["awaitingConfirm"])

        with mock.patch.object(webapp.holoo_db, "insert_article",
                               return_value={"code": "0101004", "name": "خودکار نوک مدادی"}) as ins:
            res2 = self.client.post("/api/chat", json={"message": "ثبت کن"})
        data2 = res2.get_json()
        self.assertEqual(data2.get("savedCode"), "0101004")
        ins.assert_called_once()
        product = ins.call_args.args[1]
        self.assertEqual(product["code"], "0101004")
        self.assertEqual(product["sell_price"], 65000)

    def test_step_by_step_wizard(self):
        r1 = self.client.post("/api/chat", json={"message": "خودکار نوک مدادی"}).get_json()
        self.assertEqual(r1["draft"]["name"], "خودکار نوک مدادی")
        self.assertIn("code", r1["missing"])

        r2 = self.client.post("/api/chat", json={"message": "0101004"}).get_json()
        self.assertEqual(r2["draft"]["code"], "0101004")
        self.assertIn("sell_price", r2["missing"])

        r3 = self.client.post("/api/chat", json={"message": "شصت و پنج هزار"}).get_json()
        self.assertEqual(r3["draft"]["sell_price"], 65000)

        r4 = self.client.post("/api/chat", json={"message": "بسته"}).get_json()
        self.assertEqual(r4["draft"]["unit_code"], 2)
        self.assertTrue(r4["ready"])

    def test_edit_after_ready(self):
        self.client.post("/api/chat", json={
            "message": "قلم، کدش 0101005، فروش ۱۰ هزار، واحد عدد"})
        res = self.client.post("/api/chat", json={"message": "قیمت فروش رو بکن ۱۲ هزار"}).get_json()
        self.assertEqual(res["draft"]["sell_price"], 12000)
        self.assertTrue(res["ready"])

    def test_confirm_before_ready_asks_instead(self):
        res = self.client.post("/api/chat", json={"message": "بله"}).get_json()
        self.assertNotIn("savedCode", res)
        self.assertTrue(res["missing"])

    def test_search_intent(self):
        with mock.patch.object(webapp.holoo_db, "search_articles",
                               return_value=[{"code": "0101003", "name": "کالاي نمونه", "sellPrice": 65000}]):
            res = self.client.post("/api/chat", json={"message": "جستجو کالاي نمونه"}).get_json()
        self.assertIn("0101003", res["reply"])

    def test_register_instruction_in_same_message_registers(self):
        # «بیا این کالا را با این مشخصات ثبت کن: …» — the AI does the whole
        # job in one turn (product_instructions قواعد عامل ۳).
        with mock.patch.object(webapp.holoo_db, "insert_article",
                               return_value={"code": "0101006", "internalCode": "0101004", "name": "قلم"}) as ins:
            res = self.client.post("/api/chat", json={
                "message": "بیا این کالا را با این مشخصات ثبت کن: قلم، کدش 0101006، فروش ۱۰ هزار، واحد عدد"})
        data = res.get_json()
        self.assertEqual(data.get("savedCode"), "0101006")
        ins.assert_called_once()
        product = ins.call_args.args[1]
        self.assertEqual(product["code"], "0101006")
        self.assertEqual(product["sell_price"], 10000)

    def test_register_instruction_incomplete_does_not_register(self):
        with mock.patch.object(webapp.holoo_db, "insert_article") as ins:
            res = self.client.post("/api/chat", json={
                "message": "بیا این کالا را ثبت کن: قلم، فروش ۱۰ هزار"})
        data = res.get_json()
        self.assertNotIn("savedCode", data)
        ins.assert_not_called()
        self.assertIn("code", data["missing"])

    def test_delete_is_two_step(self):
        found = [{"internalCode": "0101003", "code": "0101003", "name": "کالاي نمونه", "sellPrice": 65000}]
        with mock.patch.object(webapp.holoo_db, "find_articles", return_value=found), \
             mock.patch.object(webapp.holoo_db, "delete_article",
                               return_value={"internalCode": "0101003", "code": "0101003", "name": "کالاي نمونه"}) as dele:
            r1 = self.client.post("/api/chat", json={"message": "حذف کالا 0101003"}).get_json()
            self.assertTrue(r1["awaitingDelete"])
            dele.assert_not_called()
            r2 = self.client.post("/api/chat", json={"message": "حذف کن"}).get_json()
        self.assertEqual(r2.get("deletedCode"), "0101003")
        dele.assert_called_once()
        self.assertEqual(dele.call_args.args[1], "0101003")

    def test_instructions_endpoint(self):
        res = self.client.get("/api/instructions")
        self.assertEqual(res.status_code, 200)
        text = res.get_json()["text"]
        self.assertIn("A_Code_C", text)
        self.assertIn("ArticlePrice", text)
        self.assertIn("IncField", text)

    def test_code_suggestion_sets_draft(self):
        self.client.post("/api/chat", json={"message": "قلم جدید"})
        with mock.patch.object(webapp.holoo_db, "suggest_next_code", return_value="0101009"):
            res = self.client.post("/api/chat", json={"message": "کد بده"}).get_json()
        self.assertEqual(res["draft"]["code"], "0101009")


class ManualDraftAndRegisterTests(unittest.TestCase):
    def setUp(self):
        reset_state()
        self.client = webapp.app.test_client()

    def test_manual_draft_sync_and_register(self):
        res = self.client.post("/api/draft", json={
            "name": "دفتر", "code": "0102001", "sell_price": "30000", "unit_code": "1"})
        data = res.get_json()
        self.assertTrue(data["ready"])
        self.assertEqual(data["draft"]["sell_price"], 30000)

        with mock.patch.object(webapp.holoo_db, "insert_article",
                               return_value={"code": "0102001", "name": "دفتر"}) as ins:
            res2 = self.client.post("/api/articles", json={"product": {
                "name": "دفتر", "code": "0102001", "sell_price": "30000", "unit_code": "1"}})
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(res2.get_json()["saved"])
        self.assertEqual(ins.call_args.args[1]["name"], "دفتر")

    def test_register_validation_missing_fields(self):
        res = self.client.post("/api/articles", json={"product": {"name": "ناقص"}})
        self.assertEqual(res.status_code, 400)
        self.assertIn("missing", res.get_json())

    def test_connect_success_loads_units(self):
        with mock.patch.object(webapp.holoo_db, "test_connection",
                               return_value={"connected": True, "serverName": ".", "version": "15", "databases": ["Holoo1"]}), \
             mock.patch.object(webapp.holoo_db, "list_units", return_value=UNITS):
            res = self.client.post("/api/connect", json={"server": ".", "auth": "windows"})
        data = res.get_json()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(data["database"], "Holoo1")  # sensible default
        self.assertEqual(len(data["units"]), 2)


class AiSettingsTests(unittest.TestCase):
    def setUp(self):
        reset_state()
        ai_parser.reset_ai_config()
        self.client = webapp.app.test_client()

    def tearDown(self):
        ai_parser.reset_ai_config()

    def test_save_settings_cloud_without_key_leak(self):
        res = self.client.post("/api/ai-settings", json={
            "apiKey": "sk-secret", "baseUrl": "https://example.com/v1/", "model": "m1"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["configured"])
        self.assertEqual(data["model"], "m1")
        self.assertEqual(data["baseUrl"], "https://example.com/v1")
        self.assertNotIn("sk-secret", res.get_data(as_text=True))
        status = self.client.get("/api/ai-status").get_json()
        self.assertEqual(status["mode"], "cloud")

    def test_clear_key_back_to_local(self):
        self.client.post("/api/ai-settings", json={"apiKey": "sk-secret"})
        res = self.client.post("/api/ai-settings", json={"apiKey": ""})
        self.assertEqual(res.get_json()["mode"], "local")
        self.assertFalse(res.get_json()["configured"])

    def test_test_endpoint_without_key_reports_error(self):
        res = self.client.post("/api/ai-settings/test", json={})
        self.assertEqual(res.status_code, 502)
        self.assertFalse(res.get_json()["ok"])


class AccessTokenTests(unittest.TestCase):
    def setUp(self):
        reset_state()
        webapp._ACCESS_TOKEN = "secret42"
        self.client = webapp.app.test_client()

    def tearDown(self):
        webapp._ACCESS_TOKEN = os.environ.get("HOLOO_ACCESS_TOKEN", "").strip()

    def test_health_stays_open(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_state_requires_token(self):
        res = self.client.get("/api/state")
        self.assertEqual(res.status_code, 401)
        self.assertTrue(res.get_json()["needToken"])

    def test_header_token_ok(self):
        res = self.client.get("/api/state", headers={"X-Access-Token": "secret42"})
        self.assertEqual(res.status_code, 200)

    def test_query_token_sets_cookie(self):
        self.assertEqual(self.client.get("/api/state?token=secret42").status_code, 200)
        self.assertEqual(self.client.get("/api/state").status_code, 200)


class DriverStateTests(unittest.TestCase):
    """IM002 fix: state payload reports installed/resolved ODBC drivers."""

    def setUp(self):
        reset_state()
        self.client = webapp.app.test_client()

    def test_state_reports_installed_and_resolved_drivers(self):
        with mock.patch.object(webapp.holoo_db, "installed_odbc_drivers",
                               return_value=["ODBC Driver 18 for SQL Server"]):
            data = self.client.get("/api/state").get_json()
        self.assertEqual(data["drivers"], ["ODBC Driver 18 for SQL Server"])
        self.assertEqual(data["resolvedDriver"], "ODBC Driver 18 for SQL Server")


class PrintCardsTests(unittest.TestCase):
    """Multi-print property cards: 2 per row, 16 per A4 page."""

    def setUp(self):
        reset_state()
        self.client = webapp.app.test_client()

    def test_print_cards_page_renders_with_samples(self):
        resp = self.client.get("/print-cards")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_data(as_text=True)
        self.assertIn("چاپ گروهی کارت ملک", body)
        self.assertIn("1082", body)  # sample line from the ملک list
        self.assertIn("PER_PAGE = 16", body)

    def test_home_links_to_print_cards(self):
        body = self.client.get("/").get_data(as_text=True)
        self.assertIn("/print-cards", body)


class FrozenBuildSupportTests(unittest.TestCase):
    """Support for the PyInstaller/Inno installer build (packaging/)."""

    def test_fonts_candidates_include_dev_fonts_dir(self):
        candidates = webapp._fonts_candidates()
        self.assertTrue(candidates)
        self.assertTrue(any(os.path.isfile(os.path.join(c, "Vazirmatn-Regular.woff2"))
                            for c in candidates))

    def test_run_app_ports_default_range(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("APP_PORT", None)
            ports = run_app.candidate_ports()
        self.assertEqual(ports[0], 5005)
        self.assertIn(5014, ports)

    def test_run_app_ports_env_override_and_host(self):
        with mock.patch.dict(os.environ, {"APP_PORT": "6000", "APP_HOST": "0.0.0.0"}):
            self.assertEqual(run_app.candidate_ports(), [6000])
            self.assertEqual(run_app.bind_host(), "0.0.0.0")

    def test_installer_files_exist(self):
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for rel in ("installer/holoo_assistant.spec", "installer/HolooAssistant.iss",
                    "installer/app_icon.ico", "installer/ODBC-prerequisites.txt",
                    "packaging/build_exe.bat", "ساخت-فایل-نصبی.bat"):
            self.assertTrue(os.path.isfile(os.path.join(base, rel)), rel)
        spec_text = open(os.path.join(base, "installer/holoo_assistant.spec"),
                         encoding="utf-8").read()
        # waitress 3.x removed aio_compat; listing it makes PyInstaller log an ERROR.
        self.assertNotIn("aio_compat", spec_text)
        bat_text = open(os.path.join(base, "packaging/build_exe.bat"),
                        encoding="utf-8").read()
        # Inno may be installed per-user or to a custom folder; the
        # builder must search beyond Program Files.
        self.assertIn("LOCALAPPDATA", bat_text)
        self.assertIn("Inno Setup 6_is1", bat_text)
        self.assertIn("Inno Setup 7_is1", bat_text)
        iss_text = open(os.path.join(base, "installer/HolooAssistant.iss"),
                        encoding="utf-8").read()
        # Inno 7 deprecates the plain "x64" architecture identifier.
        self.assertIn("ArchitecturesInstallIn64BitMode=x64os", iss_text)
