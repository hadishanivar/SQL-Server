"""دستیار هلو — ثبت کالا در دیتابیس هلو با گفتگو (تایپ یا ویس).

The user chats (or speaks) in Persian; ai_parser extracts product fields
into a draft; the draft is shown in an editable form; only after explicit
confirmation («ثبت کن») is the product inserted into dbo.ARTICLE through
db.py (parameterized, transactional — same safety style as the main app).

Connection settings mirror برنامه/app.py: server (default «.»), instance /
port, database (default Holoo1), Windows or SQL authentication, ODBC driver
and the SQL Server 2008 legacy-encryption toggle.  Credentials stay in
memory only, like the main program.
"""
from __future__ import annotations

import os
import sys
from threading import RLock
from typing import Any

from flask import Flask, g, jsonify, render_template, request, send_file

import ai_parser
import db as holoo_db
from product_fields import FIELDS, blank_product, missing_required, warnings_for
from product_instructions import INSTRUCTIONS_MD, INSTRUCTIONS_TEXT

app = Flask(__name__)
app.config.update(JSON_SORT_KEYS=False, MAX_CONTENT_LENGTH=2 * 1024 * 1024)

# Optional shared access token for server deployments (env HOLOO_ACCESS_TOKEN).
# Local desktop use (the default) needs no token.  When set, every request
# must carry it (header X-Access-Token, cookie, or ?token=... on first visit);
# /api/health stays open for uptime checks.
_ACCESS_TOKEN = os.environ.get("HOLOO_ACCESS_TOKEN", "").strip()


@app.before_request
def _token_gate():
    if not _ACCESS_TOKEN or request.path == "/api/health":
        return None
    provided = (request.headers.get("X-Access-Token")
                or request.args.get("token")
                or request.cookies.get("holoo_token"))
    if provided and provided == _ACCESS_TOKEN:
        if request.args.get("token"):
            g._set_token_cookie = True
        return None
    return jsonify(error="برای این دستیار رمز دسترسی لازم است.", needToken=True), 401


@app.after_request
def _token_cookie(response):
    if getattr(g, "_set_token_cookie", False):
        response.set_cookie("holoo_token", _ACCESS_TOKEN,
                            max_age=30 * 24 * 3600, httponly=True, samesite="Lax")
    return response

_lock = RLock()
_state: dict[str, Any] = {
    "config": None,
    "units": [],
    "draft": blank_product(),
    "messages": [],
    "expected": None,
    "awaiting_confirm": False,
    "asked_specs": False,
    "awaiting_delete": None,
}


# --------------------------------------------------------------------------
# Draft helpers
# --------------------------------------------------------------------------
def _units_or_none():
    return _state["units"] or None


def _refresh_draft():
    _state["draft"] = holoo_db.resolve_unit(_state["draft"], _units_or_none())
    return _state["draft"]


def _missing() -> list[str]:
    return missing_required(_refresh_draft(), _units_or_none())


def _draft_payload(extra: dict | None = None) -> dict:
    draft = _refresh_draft()
    missing = missing_required(draft, _units_or_none())
    payload = {
        "draft": draft,
        "missing": missing,
        "ready": not missing,
        "warnings": warnings_for(draft),
        "awaitingConfirm": _state["awaiting_confirm"],
        "awaitingDelete": _state.get("awaiting_delete") is not None,
        "connected": _state["config"] is not None,
        "ai": ai_parser.ai_status(),
        "drivers": holoo_db.installed_odbc_drivers(),
        "resolvedDriver": holoo_db.resolve_driver(_state["config"] or {}),
    }
    if extra:
        payload.update(extra)
    return payload


def _append(role: str, text: str) -> None:
    _state["messages"].append({"role": role, "text": text})
    _state["messages"] = _state["messages"][-100:]


def _reset_draft() -> None:
    _state["draft"] = blank_product()
    _state["expected"] = None
    _state["awaiting_confirm"] = False
    _state["asked_specs"] = False
    _state["awaiting_delete"] = None


def _field_label(key: str) -> str:
    for f in FIELDS:
        if f["key"] == key:
            return f["label"]
    return {"unit_code": "واحد"}.get(key, key)


def _filled_text(updates: dict) -> str:
    parts = []
    for key, value in updates.items():
        label = "واحد" if key == "unit_name" else _field_label(key)
        shown = ai_parser.format_money_fa(value) if isinstance(value, int) else str(value)
        parts.append(f"{label}: {shown}")
    return "، ".join(parts)


def _ready_reply() -> str:
    draft = _refresh_draft()
    lines = ai_parser.summary_lines(draft)
    text = "همه اطلاعات لازم آماده‌ست:\n" + "\n".join("• " + line for line in lines)
    warns = warnings_for(draft)
    if warns:
        text += "\n" + "\n".join("⚠️ " + w for w in warns)
    has_specs = any(draft.get(f"spec{i}") for i in range(1, 11))
    if not _state["asked_specs"] and not has_specs:
        _state["asked_specs"] = True
        _state["expected"] = "specs"
        _state["awaiting_confirm"] = True
        text += ("\nمشخصات فنی هم داری؟ (رنگ، جنس، اندازه… با کاما جدا کن؛ "
                 "یا نادیده بگیر و بگو «ثبت کن».)")
    else:
        _state["expected"] = None
        _state["awaiting_confirm"] = True
        text += "\nاگه درسته بگو «ثبت کن»؛ اگه چیزی اشتباهه همین‌جا اصلاحش کن (مثلاً: قیمت فروش رو بکن ۷۰ هزار)."
    return text


def _register(product: dict) -> dict:
    if not _state["config"]:
        raise RuntimeError("ابتدا اتصال به دیتابیس هلو را برقرار کنید (پنل اتصال بالای صفحه).")
    return holoo_db.insert_article(_state["config"], product, _units_or_none())


def _do_delete(internal_code: str) -> dict:
    if not _state["config"]:
        raise RuntimeError("ابتدا اتصال به دیتابیس هلو را برقرار کنید (پنل اتصال بالای صفحه).")
    return holoo_db.delete_article(_state["config"], internal_code)


# --------------------------------------------------------------------------
# Pages / static helpers
# --------------------------------------------------------------------------
@app.get("/")
def home():
    return render_template("index.html")


def _fonts_candidates() -> list[str]:
    """Where the bundled Vazirmatn fonts live: dev tree or frozen build.

    Dev:  ../برنامه/static/fonts (shared with the main program).
    Frozen (PyInstaller): datas are bundled under the resource dir
    (``fonts/`` next to templates/static, or in ``_internal/`` onedir).
    """
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [os.path.join(here, "..", "برنامه", "static", "fonts")]
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        exe_dir = os.path.dirname(sys.executable)
        candidates += [
            os.path.join(meipass, "fonts"),
            os.path.join(meipass, "_internal", "fonts"),
            os.path.join(exe_dir, "fonts"),
            os.path.join(exe_dir, "_internal", "fonts"),
        ]
    return candidates


@app.get("/fonts/<path:filename>")
def fonts(filename: str):
    """Vazirmatn woff2 files reused from the main program / bundled in the exe."""
    safe = os.path.basename(filename)
    if not safe.endswith(".woff2"):
        return jsonify(error="فونت پیدا نشد."), 404
    for base in _fonts_candidates():
        path = os.path.join(base, safe)
        if os.path.isfile(path):
            return send_file(path, mimetype="font/woff2")
    return jsonify(error="فونت پیدا نشد."), 404


@app.get("/api/health")
def health():
    return jsonify(ok=True, connected=_state["config"] is not None, ai=ai_parser.ai_status())


@app.get("/api/fields")
def fields():
    return jsonify(fields=FIELDS)


@app.get("/api/ai-status")
def ai_status():
    return jsonify(ai_parser.ai_status())


@app.post("/api/ai-settings")
def update_ai_settings():
    """Runtime AI settings from the UI (key stays server-side, in memory)."""
    data = request.get_json(silent=True) or {}
    with _lock:
        status = ai_parser.set_ai_config(
            api_key=data.get("apiKey") if "apiKey" in data else None,
            base_url=str(data.get("baseUrl") or "").strip() or None,
            model=str(data.get("model") or "").strip() or None,
        )
    return jsonify(status)


@app.post("/api/ai-settings/test")
def test_ai_settings():
    result = ai_parser.test_ai_connection()
    return jsonify(result), (200 if result.get("ok") else 502)


@app.get("/print-cards")
def print_cards():
    """چاپ گروهی کارت ملک: ۲ کارت در هر ردیف، ۱۶ کارت در هر صفحهٔ A4."""
    return render_template("print_cards.html")


@app.get("/api/instructions")
def instructions():
    """دستورالعمل رسمی برنامه (همان متنی که پرامپت هوش مصنوعی ابری هم می‌خواند)."""
    return jsonify(text=INSTRUCTIONS_TEXT, markdown=INSTRUCTIONS_MD, fields=FIELDS)


@app.get("/api/state")
def state():
    with _lock:
        return jsonify(_draft_payload({"messages": _state["messages"]}))


# --------------------------------------------------------------------------
# Connection (same style as the main program)
# --------------------------------------------------------------------------
@app.post("/api/connect")
def connect():
    data = request.get_json(silent=True) or {}
    config = {
        "server": str(data.get("server") or ".").strip() or ".",
        "instance": str(data.get("instance", "")).strip(),
        "port": str(data.get("port", "")).strip(),
        "database": str(data.get("database") or holoo_db.DEFAULT_DATABASE).strip(),
        "auth": data.get("auth", "windows"),
        "driver": data.get("driver", "ODBC Driver 17 for SQL Server"),
        "encrypt": not bool(data.get("legacy2008", False)),
    }
    if config["auth"] == "sql":
        config["username"] = str(data.get("username", "")).strip()
        config["password"] = str(data.get("password", ""))
        if not config["username"] or not config["password"]:
            return jsonify(error="نام کاربری و رمز SQL را وارد کنید."), 400
    if config["instance"] and config["port"]:
        return jsonify(error="پورت و Instance را هم‌زمان وارد نکنید."), 400
    try:
        result = holoo_db.test_connection(config)
    except Exception as exc:
        with _lock:
            _state["config"] = None
            _state["units"] = []
        return jsonify(error=f"اتصال برقرار نشد: {exc}"), 503
    units: list[dict] = []
    unit_error = None
    try:
        units = holoo_db.list_units(config)
    except Exception as exc:  # connected, but UNIT unreadable in this version
        unit_error = f"جدول UNIT خوانده نشد: {exc}"
    with _lock:
        _state["config"] = config
        _state["units"] = units
        _refresh_draft()
    payload = dict(result)
    payload.update({"database": config["database"], "units": units})
    if unit_error:
        payload["warning"] = unit_error
    return jsonify(payload)


@app.get("/api/units")
def units():
    with _lock:
        if not _state["config"]:
            return jsonify(error="ابتدا اتصال را برقرار کنید."), 503
        try:
            _state["units"] = holoo_db.list_units(_state["config"])
        except Exception as exc:
            return jsonify(error=str(exc)), 503
        return jsonify(units=_state["units"])


# --------------------------------------------------------------------------
# Articles
# --------------------------------------------------------------------------
@app.get("/api/articles/search")
def search_articles():
    with _lock:
        if not _state["config"]:
            return jsonify(error="ابتدا اتصال را برقرار کنید."), 503
        query = str(request.args.get("q", "")).strip()
        if not query:
            return jsonify(error="عبارت جستجو را وارد کنید."), 400
        try:
            results = holoo_db.search_articles(_state["config"], query)
        except Exception as exc:
            return jsonify(error=str(exc)), 503
        return jsonify(results=results)


@app.get("/api/articles/next-code")
def next_code():
    with _lock:
        if not _state["config"]:
            return jsonify(error="ابتدا اتصال را برقرار کنید."), 503
        try:
            code = holoo_db.suggest_next_code(_state["config"])
        except Exception as exc:
            return jsonify(error=str(exc)), 503
        if code:
            _state["draft"]["code"] = code
        return jsonify(_draft_payload({"code": code}))


@app.post("/api/draft")
def update_draft():
    """Manual form edits -> draft (empty string clears a field)."""
    data = request.get_json(silent=True) or {}
    updates = ai_parser.clean_updates(data, keep_none=True)
    with _lock:
        for key, value in updates.items():
            _state["draft"][key] = value
        draft = _refresh_draft()
        missing = missing_required(draft, _units_or_none())
        _state["awaiting_confirm"] = not missing
        if missing:
            _, expected = ai_parser.next_question(draft, missing, _units_or_none())
            _state["expected"] = expected
        return jsonify(_draft_payload())


@app.post("/api/articles")
def register_article():
    """ثبت نهایی کالا در دیتابیس (از فرم، یا از پیش‌نویس چت)."""
    data = request.get_json(silent=True) or {}
    with _lock:
        if isinstance(data.get("product"), dict):
            product = ai_parser.clean_updates(data["product"], keep_none=True)
            product = holoo_db.resolve_unit(product, _units_or_none())
            _state["draft"] = {**blank_product(), **product}
        else:
            product = _refresh_draft()
        missing = missing_required(product, _units_or_none())
        if missing:
            labels = "، ".join(_field_label(k) for k in missing)
            return jsonify(error=f"این فیلدها خالی است: {labels}", missing=missing), 400
        try:
            result = _register(product)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except Exception as exc:
            return jsonify(error=f"ثبت انجام نشد: {exc}"), 503
        summary = ai_parser.summary_lines(product)
        _append("assistant", "کالا با موفقیت در دیتابیس هلو ثبت شد:\n" +
                "\n".join("• " + line for line in summary[:3]))
        _reset_draft()
        return jsonify(saved=True, code=result["code"],
                       internalCode=result.get("internalCode"), name=result["name"],
                       draft=blank_product())


# --------------------------------------------------------------------------
# Chat
# --------------------------------------------------------------------------
@app.post("/api/chat/reset")
def chat_reset():
    with _lock:
        _reset_draft()
        _state["messages"] = []
        return jsonify(_draft_payload({"ok": True}))


@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify(error="پیام خالی است."), 400

    with _lock:
        intent, payload = ai_parser.detect_intent(message)
        history = [m for m in _state["messages"][-6:]]
        _append("user", message)

        def done(reply: str, **extra):
            _append("assistant", reply)
            return jsonify(_draft_payload({"reply": reply, **extra}))

        def _execute_delete(done_fn, pending: dict):
            try:
                result = _do_delete(pending["internalCode"])
            except ValueError as exc:
                _state["awaiting_delete"] = None
                return done_fn(f"حذف نشد: {exc}")
            except Exception as exc:
                _state["awaiting_delete"] = None
                return done_fn(f"حذف انجام نشد: {exc}")
            _state["awaiting_delete"] = None
            return done_fn(
                f"✅ کالا حذف شد: {result['name']} "
                f"(کد نمایشی {result['code']}، کد داخلی {result['internalCode']})",
                deletedCode=result["code"])

        if intent == "reset":
            _reset_draft()
            _state["messages"] = []
            return done("از اول شروع کردیم. نام کالای جدید چیه؟", reset=True)

        if intent == "greeting":
            if _missing():
                question, _ = ai_parser.next_question(_refresh_draft(), _missing(), _units_or_none())
                return done(f"سلام! من دستیار هلو هستم؛ کالاها رو با چت یا ویس ثبت می‌کنم. {question}")
            return done("سلام! پیش‌نویس کالا آماده‌ست؛ اگه درسته بگو «ثبت کن».")

        if intent == "code_suggestion":
            if not _state["config"]:
                return done("برای پیشنهاد کد باید به دیتابیس وصل باشی. از پنل اتصال بالای صفحه وصل شو، بعد دوباره بگو «کد بده».")
            try:
                code = holoo_db.suggest_next_code(_state["config"])
            except Exception as exc:
                return done(f"کد پیشنهاد نشد: {exc}")
            if code:
                _state["draft"]["code"] = code
                _refresh_draft()
            missing = _missing()
            if missing:
                question, expected = ai_parser.next_question(_refresh_draft(), missing, _units_or_none())
                _state["expected"] = expected
                return done(f"کد پیشنهادی دیتابیس: {ai_parser.fa_digits(code)}\n{question}")
            return done(f"کد پیشنهادی دیتابیس: {ai_parser.fa_digits(code)}\n" + _ready_reply())

        if intent == "search":
            if not _state["config"]:
                return done("برای جستجو باید به دیتابیس هلو وصل باشی؛ از پنل اتصال بالا وصل شو.")
            if not payload:
                return done("دنبال چی بگردم؟ اسم یا کد کالا رو بگو؛ مثلاً: جستجو خودکار")
            try:
                results = holoo_db.search_articles(_state["config"], payload)
            except Exception as exc:
                return done(f"جستجو انجام نشد: {exc}")
            if not results:
                return done(f"کالایی با «{payload}» پیدا نکردم. شاید هنوز ثبت نشده؛ می‌خوای ثبتش کنیم؟ نام کالا رو بگو.")
            lines = [f"• {r['code']} — {r['name']}" +
                     (f" (فروش: {ai_parser.format_money_fa(r['sellPrice'])})" if r.get("sellPrice") else "")
                     for r in results[:10]]
            return done("این کالاها پیدا شدن:\n" + "\n".join(lines))

        if intent == "delete":
            # Two-step delete: a bare confirm word while a delete is pending
            # (or «حذف کن» with nothing after it) executes the deletion.
            pending = _state.get("awaiting_delete")
            if pending and not payload:
                return _execute_delete(done, pending)
            if not _state["config"]:
                return done("برای حذف کالا باید به دیتابیس هلو وصل باشی؛ از پنل اتصال بالا وصل شو.")
            if not payload:
                return done("کد یا نام کالایی که باید حذف شود را بگو؛ مثلاً: حذف کالا 0101003")
            try:
                results = holoo_db.find_articles(_state["config"], payload)
            except Exception as exc:
                return done(f"جستجو برای حذف انجام نشد: {exc}")
            if not results:
                return done(f"کالایی با «{payload}» پیدا نکردم؛ چیزی حذف نشد.")
            if len(results) > 1:
                lines = [f"• کد نمایشی {r['code']} (داخلی {r.get('internalCode')}) — {r['name']}"
                         for r in results[:10]]
                return done("چند کالا پیدا شد؛ با کد دقیق مشخص کن کدام حذف شود:\n" + "\n".join(lines))
            target = results[0]
            _state["awaiting_delete"] = target
            return done(
                f"کالای «{target['name']}» (کد نمایشی {target['code']}، کد داخلی {target.get('internalCode')}) "
                "برای حذف انتخاب شد.\n"
                "⚠️ حذف فیزیکی است و از دیتابیس پاک می‌شود. برای حذف قطعی بگو «حذف کن» یا «مطمئنم»؛ "
                "برای انصراف «لغو».")

        if _state.get("awaiting_delete") and (
                intent == "confirm" or "مطمئنم" in ai_parser.normalize(message)):
            return _execute_delete(done, _state["awaiting_delete"])

        if intent == "cancel":
            _state["awaiting_confirm"] = False
            _state["awaiting_delete"] = None
            _state["expected"] = None
            return done("لغو شد؛ چیزی ثبت یا حذف نشد. پیش‌نویس رو نگه داشتم؛ هر وقت خواستی اصلاحش کن یا بگو «ثبت کن».")

        # Normal message (also the register path): extract first, then act.
        # «بیا این کالا را با این مشخصات ثبت کن: …» registers in this same
        # turn when the specs are complete — the user's own instruction in
        # the message is the confirmation (product_instructions قواعد عامل ۳).
        registration_requested = intent == "confirm"
        updates, engine, llm_action = ai_parser.extract(
            message, _state["draft"], _state["expected"], history)
        if llm_action == "register":
            registration_requested = True
        if updates:
            _state["draft"] = {**_state["draft"], **updates}
            _refresh_draft()
            _state["asked_specs"] = _state["asked_specs"] or any(k.startswith("spec") for k in updates)
        missing = _missing()
        if missing:
            _state["awaiting_confirm"] = False
            question, expected = ai_parser.next_question(_refresh_draft(), missing, _units_or_none())
            _state["expected"] = expected
            if updates:
                prefix = "گرفتم: " + _filled_text(updates)
                if registration_requested:
                    prefix += "\nهنوز برای ثبت این‌ها کم است:"
                return done(f"{prefix}\n{question}", engine=engine)
            if registration_requested:
                return done(f"هنوز اطلاعات لازم کامل نیست؛ ثبت انجام نشد.\n{question}", engine=engine)
            return done(f"متوجه نشدم؛ دوباره بگو.\n{question}", engine=engine)

        if registration_requested:
            product = _refresh_draft()
            try:
                result = _register(product)
            except ValueError as exc:
                return done(f"ثبت نشد: {exc}\nمی‌تونی همین‌جا اصلاحش کنی؛ مثلاً کد جدید بده.", engine=engine)
            except Exception as exc:
                return done(f"ثبت انجام نشد: {exc}", engine=engine)
            summary = ai_parser.summary_lines(product)
            warns = warnings_for(product)
            _reset_draft()
            reply = ("✅ کالا در دیتابیس هلو ثبت شد:\n"
                     + "\n".join("• " + line for line in summary[:5])
                     + f"\nکد داخلی: {ai_parser.fa_digits(result.get('internalCode', ''))}")
            if warns:
                reply += "\n" + "\n".join("⚠️ " + w for w in warns)
            reply += "\nبرای کالای بعدی نامش رو بگو."
            return done(reply, engine=engine, savedCode=result["code"])

        return done(_ready_reply(), engine=engine)


if __name__ == "__main__":
    app.run(host=os.environ.get("APP_HOST", "127.0.0.1"),
            port=int(os.environ.get("APP_PORT", "5005")), debug=False)
