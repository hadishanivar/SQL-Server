"use strict";
/* دستیار هلو — chat/voice UI. All API calls are same-origin relative URLs. */

const $ = (id) => document.getElementById(id);
const messagesEl = $("messages");
const inputEl = $("msgInput");
const chipsEl = $("chips");
const formEl = $("productForm");
const warningsEl = $("warnings");
const missingEl = $("missingHint");

let fieldsDef = [];
let units = [];
let connected = false;
let draftTimer = null;

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */
function toast(text, isErr = false) {
  const t = $("toast");
  t.textContent = text;
  t.className = "toast" + (isErr ? " err" : "");
  t.hidden = false;
  clearTimeout(t._hide);
  t._hide = setTimeout(() => { t.hidden = true; }, 4500);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const tok = localStorage.getItem("holooToken");
  if (tok) headers["X-Access-Token"] = tok;
  const fetchOptions = { ...options, headers };
  delete fetchOptions._retried;
  const res = await fetch(path, fetchOptions);
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && data.needToken && !options._retried) {
    const entered = prompt("رمز دسترسی دستیار هلو را وارد کنید:");
    if (entered) {
      localStorage.setItem("holooToken", entered);
      return api(path, { ...options, _retried: true });
    }
  }
  if (!res.ok) throw new Error(data.error || `خطای ${res.status}`);
  return data;
}

function updateAiBadge(ai) {
  const badge = $("aiBadge");
  if (!ai) return;
  badge.textContent = ai.mode === "cloud"
    ? `هوش مصنوعی ابری: ${ai.model}`
    : "هوش مصنوعی محلی فارسی (بدون کلید)";
  if (ai.baseUrl) $("aiBaseUrl").value = ai.baseUrl;
  if (ai.model) $("aiModel").value = ai.model;
}

function bubble(role, text) {
  const div = document.createElement("div");
  div.className = "bubble " + role;
  div.textContent = text;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

function speak(text) {
  if (!$("ttsToggle").checked || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text.replace(/[•✅⚠️]/g, ""));
    utter.lang = "fa-IR";
    utter.rate = 1;
    const voice = window.speechSynthesis.getVoices().find((v) => v.lang && v.lang.startsWith("fa"));
    if (voice) utter.voice = voice;
    window.speechSynthesis.speak(utter);
  } catch (_) { /* speech is a nicety, never block the chat */ }
}

/* ------------------------------------------------------------------ */
/* Product form (generated from /api/fields — single source of truth) */
/* ------------------------------------------------------------------ */
function buildForm() {
  formEl.innerHTML = "";
  let specsTitleAdded = false;
  for (const f of fieldsDef) {
    if (f.spec_index && !specsTitleAdded) {
      specsTitleAdded = true;
      const h = document.createElement("div");
      h.className = "specs-title";
      h.textContent = "مشخصات فنی (Other1 تا Other10 در دیتابیس)";
      formEl.appendChild(h);
    }
    const label = document.createElement("label");
    if (["name", "description", "manufacturer", "model", "place"].includes(f.key)) label.className = "full";
    label.appendChild(document.createTextNode(f.label + (f.required ? " *" : "")));
    let input;
    if (f.kind === "unit") {
      input = document.createElement("select");
      input.id = "field_unit_code";
      input.innerHTML = '<option value="">— انتخاب واحد —</option>';
    } else if (f.kind === "bool") {
      input = document.createElement("input");
      input.type = "checkbox";
      input.id = "field_" + f.key;
    } else if (f.kind === "select") {
      input = document.createElement("select");
      input.id = "field_" + f.key;
      input.innerHTML = (f.options || []).map((o) =>
        `<option value="${escapeHtml(o[0])}">${escapeHtml(o[1])}</option>`).join("");
    } else {
      input = document.createElement(f.key === "description" ? "textarea" : "input");
      input.id = "field_" + f.key;
      if (f.kind === "date") input.type = "date";
      if (["money", "percent", "number"].includes(f.kind)) { input.inputMode = "numeric"; input.dir = "ltr"; }
      if (f.key === "description") input.rows = 2;
    }
    input.dataset.key = f.key;
    input.addEventListener("input", scheduleDraftSync);
    input.addEventListener("change", scheduleDraftSync);
    label.appendChild(input);
    formEl.appendChild(label);
  }
  fillUnitOptions();
}

function fillUnitOptions() {
  const sel = $("field_unit_code");
  if (!sel) return;
  const current = sel.value;
  sel.innerHTML = '<option value="">— انتخاب واحد —</option>' +
    units.map((u) => `<option value="${u.code}">${escapeHtml(u.name)}</option>`).join("");
  sel.value = current;
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function collectForm() {
  const out = {};
  for (const f of fieldsDef) {
    const el = document.getElementById("field_" + f.key);
    if (!el) continue;
    out[f.key] = f.kind === "bool" ? el.checked : el.value.trim();
  }
  const unitSel = $("field_unit_code");
  if (unitSel) out.unit_code = unitSel.value;
  return out;
}

function fillDriverOptions(drivers, resolved) {
  const sel = $("cfgDriver");
  if (!sel || !drivers) return; // drivers are only sent with state payloads
  const wanted = resolved || sel.value;
  const list = drivers.length ? drivers : [sel.value];
  const ordered = [
    ...list.filter((d) => /sql server/i.test(d)),
    ...list.filter((d) => !/sql server/i.test(d)),
  ];
  sel.innerHTML = "";
  for (const name of ordered) {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name.replace(" for SQL Server", "");
    sel.appendChild(opt);
  }
  if (ordered.includes(wanted)) sel.value = wanted;
  const hint = $("driverHint");
  if (hint) {
    hint.textContent = drivers.length
      ? "درایور انتخاب‌شده: " + sel.value
      : "درایور ODBCـی روی سیستم پیدا نشد؛ ODBC Driver 17 یا 18 نسخهٔ ۶۴ بیتی نصب کنید.";
  }
}

function applyDraft(payload) {
  if (!payload || !payload.draft) return;
  fillDriverOptions(payload.drivers, payload.resolvedDriver);
  const draft = payload.draft;
  for (const f of fieldsDef) {
    if (f.kind === "unit") continue;
    const el = document.getElementById("field_" + f.key);
    if (!el || document.activeElement === el) continue;
    const v = draft[f.key];
    if (f.kind === "bool") el.checked = !!v;
    else el.value = v === null || v === undefined ? "" : String(v);
  }
  const unitSel = $("field_unit_code");
  if (unitSel && draft.unit_code !== null && draft.unit_code !== undefined) {
    unitSel.value = String(draft.unit_code);
  }
  const warns = payload.warnings || [];
  if (warns.length) {
    warningsEl.hidden = false;
    warningsEl.innerHTML = warns.map(escapeHtml).join("<br>");
  } else {
    warningsEl.hidden = true;
    warningsEl.textContent = "";
  }
  const labels = {};
  fieldsDef.forEach((f) => { labels[f.key] = f.label; });
  labels.unit_code = "واحد";
  if (payload.missing && payload.missing.length) {
    missingEl.innerHTML = "هنوز این‌ها لازم است: <b>" +
      payload.missing.map((k) => escapeHtml(labels[k] || k)).join("، ") + "</b>";
  } else {
    missingEl.textContent = "همه اطلاعات لازم کامل است؛ می‌توانی ثبت کنی. ✅";
  }
  renderChips(payload);
}

function scheduleDraftSync() {
  clearTimeout(draftTimer);
  draftTimer = setTimeout(async () => {
    try {
      const data = await api("/api/draft", { method: "POST", body: JSON.stringify(collectForm()) });
      applyDraft(data);
    } catch (_) { /* keep typing; next change resyncs */ }
  }, 450);
}

function renderChips(payload) {
  chipsEl.innerHTML = "";
  const mk = (text, action) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "chip"; b.textContent = text;
    b.addEventListener("click", action);
    chipsEl.appendChild(b);
  };
  if (payload && payload.awaitingDelete) {
    mk("🗑️ بله، حذف کن", () => sendMessage("حذف کن"));
    mk("انصراف", () => sendMessage("لغو"));
  }
  if (payload && payload.awaitingConfirm) {
    mk("✅ بله، ثبت کن", () => sendMessage("ثبت کن"));
  }
  if (payload && (payload.missing || []).includes("unit_code") && units.length) {
    units.slice(0, 8).forEach((u) => mk("واحد: " + u.name, () => sendMessage("واحد " + u.name)));
  }
  if (payload && (payload.missing || []).includes("code") && connected) {
    mk("🔢 کد پیشنهادی بده", () => sendMessage("کد بده"));
  }
}

/* ------------------------------------------------------------------ */
/* Chat                                                                */
/* ------------------------------------------------------------------ */
async function sendMessage(text) {
  const clean = String(text || "").trim();
  if (!clean) return;
  bubble("user", clean);
  inputEl.value = "";
  try {
    const data = await api("/api/chat", { method: "POST", body: JSON.stringify({ message: clean }) });
    if (data.reset) {
      messagesEl.innerHTML = "";
    }
    if (data.reply) {
      bubble("assistant", data.reply);
      speak(data.reply);
    }
    if (data.savedCode) toast(`کالا با کد «${data.savedCode}» در دیتابیس هلو ثبت شد ✅`);
    applyDraft(data);
  } catch (err) {
    bubble("error", err.message);
  }
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(inputEl.value);
});

$("resetBtn").addEventListener("click", async () => {
  try {
    const data = await api("/api/chat/reset", { method: "POST", body: "{}" });
    messagesEl.innerHTML = "";
    bubble("assistant", "کالای جدید از اول شروع شد. نام کالا چیه؟");
    applyDraft(data);
    inputEl.focus();
  } catch (err) { toast(err.message, true); }
});

/* ------------------------------------------------------------------ */
/* Voice input (Web Speech API, fa-IR)                                 */
/* ------------------------------------------------------------------ */
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let recording = false;

if (!SpeechRecognition) {
  $("micBtn").disabled = true;
  $("voiceHint").textContent = "مرورگرت از تشخیص گفتار پشتیبانی نمی‌کند؛ برای ویس از Chrome استفاده کن — تایپ کردن همیشه کار می‌کند.";
} else {
  recognition = new SpeechRecognition();
  recognition.lang = "fa-IR";
  recognition.interimResults = true;
  recognition.continuous = false;

  let finalText = "";
  recognition.onresult = (event) => {
    let interim = "";
    finalText = "";
    for (const result of event.results) {
      if (result.isFinal) finalText += result[0].transcript;
      else interim += result[0].transcript;
    }
    inputEl.value = (finalText + interim).trim();
  };
  recognition.onerror = (event) => {
    recording = false;
    $("micBtn").classList.remove("recording");
    if (event.error === "not-allowed") toast("دسترسی به میکروفون داده نشد؛ اجازه میکروفون مرورگر را بده.", true);
  };
  recognition.onend = () => {
    recording = false;
    $("micBtn").classList.remove("recording");
    const text = inputEl.value.trim();
    if (text) sendMessage(text);
  };

  $("micBtn").addEventListener("click", () => {
    if (recording) { recognition.stop(); return; }
    try {
      inputEl.value = "";
      recognition.start();
      recording = true;
      $("micBtn").classList.remove("recording"); // re-add below after paint
      requestAnimationFrame(() => $("micBtn").classList.add("recording"));
    } catch (_) { /* already started */ }
  });
}

/* ------------------------------------------------------------------ */
/* Connection                                                          */
/* ------------------------------------------------------------------ */
$("connToggle").addEventListener("click", () => {
  const body = $("connBody");
  body.hidden = !body.hidden;
  $("connChevron").textContent = body.hidden ? "▾" : "▴";
});
$("cfgAuth").addEventListener("change", (e) => {
  document.querySelectorAll(".sql-only").forEach((el) => { el.hidden = e.target.value !== "sql"; });
});

function setConnected(ok, text) {
  connected = ok;
  const badge = $("connBadge");
  badge.className = "badge " + (ok ? "badge-on" : "badge-off");
  badge.textContent = "دیتابیس: " + (ok ? "وصل است" : "وصل نیست");
  const status = $("connStatus");
  status.textContent = text || (ok ? "متصل شد ✅" : "");
  status.className = "status-text " + (ok ? "ok" : "err");
}

$("connectBtn").addEventListener("click", async () => {
  const btn = $("connectBtn");
  btn.disabled = true;
  const config = {
    server: $("cfgServer").value,
    instance: $("cfgInstance").value,
    port: $("cfgPort").value,
    database: $("cfgDatabase").value,
    auth: $("cfgAuth").value,
    username: $("cfgUsername").value,
    password: $("cfgPassword").value,
    driver: $("cfgDriver").value,
    legacy2008: $("cfgLegacy").checked,
  };
  try {
    const data = await api("/api/connect", { method: "POST", body: JSON.stringify(config) });
    units = data.units || [];
    fillUnitOptions();
    setConnected(true, `وصل شد ✅ سرور: ${data.serverName || ""} | دیتابیس: ${data.database} | ${units.length} واحد`);
    if (data.warning) toast(data.warning, true);
    bubble("assistant", `به دیتابیس «${data.database}» وصل شدم. حالا نام کالا رو بگو یا بگو: جستجو <اسم کالا>`);
    const st = await api("/api/state");
    applyDraft(st);
  } catch (err) {
    setConnected(false, err.message);
  } finally {
    btn.disabled = false;
  }
});

/* ------------------------------------------------------------------ */
/* AI settings panel                                                   */
/* ------------------------------------------------------------------ */
$("aiToggle").addEventListener("click", () => {
  const body = $("aiBody");
  body.hidden = !body.hidden;
  $("aiChevron").textContent = body.hidden ? "▾" : "▴";
});

const AI_PRESETS = {
  openai: { baseUrl: "https://api.openai.com/v1", model: "gpt-4o-mini" },
  openrouter: { baseUrl: "https://openrouter.ai/api/v1", model: "openai/gpt-4o-mini" },
};
$("aiProvider").addEventListener("change", (e) => {
  const preset = AI_PRESETS[e.target.value];
  if (!preset) return;
  $("aiBaseUrl").value = preset.baseUrl;
  $("aiModel").value = preset.model;
});

function aiStatusText(text, ok) {
  const el = $("aiStatus");
  el.textContent = text;
  el.className = "status-text " + (ok ? "ok" : "err");
}

$("aiSaveBtn").addEventListener("click", async () => {
  try {
    const data = await api("/api/ai-settings", {
      method: "POST",
      body: JSON.stringify({
        apiKey: $("aiKey").value,
        baseUrl: $("aiBaseUrl").value,
        model: $("aiModel").value,
      }),
    });
    updateAiBadge(data);
    $("aiKey").value = "";
    aiStatusText(data.configured ? `هوش مصنوعی ابری فعال شد ✅ مدل: ${data.model}` : "حالت محلی فعال است.", true);
  } catch (err) { aiStatusText(err.message, false); }
});

$("aiLocalBtn").addEventListener("click", async () => {
  try {
    const data = await api("/api/ai-settings", { method: "POST", body: JSON.stringify({ apiKey: "" }) });
    updateAiBadge(data);
    $("aiKey").value = "";
    aiStatusText("حالت محلی (بدون کلید) فعال است.", true);
  } catch (err) { aiStatusText(err.message, false); }
});

$("aiTestBtn").addEventListener("click", async () => {
  aiStatusText("در حال تست اتصال هوش مصنوعی…", true);
  try {
    const data = await api("/api/ai-settings/test", { method: "POST", body: "{}" });
    aiStatusText(`اتصال هوش مصنوعی برقرار است ✅ مدل ${data.model} — حدود ${data.latencyMs} میلی‌ثانیه`, true);
  } catch (err) { aiStatusText(err.message, false); }
});

/* ------------------------------------------------------------------ */
/* Register / next code                                                */
/* ------------------------------------------------------------------ */
$("registerBtn").addEventListener("click", async () => {
  const btn = $("registerBtn");
  btn.disabled = true;
  try {
    const data = await api("/api/articles", {
      method: "POST", body: JSON.stringify({ product: collectForm() }),
    });
    bubble("assistant", `✅ کالا ثبت شد: ${data.name} (کد ${data.code})`);
    toast(`کالا با کد «${data.code}» ثبت شد ✅`);
    if (data.errors) { /* noop */ }
    const st = await api("/api/state").catch(() => null);
    if (st) applyDraft(st);
  } catch (err) {
    bubble("error", "ثبت نشد: " + err.message);
    toast("ثبت نشد: " + err.message, true);
    const st = await api("/api/state").catch(() => null);
    if (st) applyDraft(st);
  } finally {
    btn.disabled = false;
  }
});

$("nextCodeBtn").addEventListener("click", async () => {
  try {
    const data = await api("/api/articles/next-code");
    applyDraft(data);
    if (data.code) toast(`کد پیشنهادی: ${data.code}`);
  } catch (err) {
    toast(err.message, true);
  }
});

/* ------------------------------------------------------------------ */
/* Init                                                                */
/* ------------------------------------------------------------------ */
(async function init() {
  try {
    const f = await api("/api/fields");
    fieldsDef = f.fields || [];
    buildForm();
  } catch (err) {
    bubble("error", "فرم بارگذاری نشد: " + err.message);
  }
  try {
    const st = await api("/api/state");
    updateAiBadge(st.ai || {});
    connected = !!st.connected;
    if (connected) setConnected(true, "متصل است ✅");
    for (const m of st.messages || []) bubble(m.role === "user" ? "user" : "assistant", m.text);
    if (!(st.messages || []).length) {
      bubble("assistant",
        "سلام! من دستیار هلو هستم. اطلاعات کالا رو با چت یا ویس بگو، من فیلدها رو پر می‌کنم و بعد از تأیید تو در دیتابیس هلو ثبتش می‌کنم.\n" +
        "مثلاً: «خودکار نوک مدادی، خرید پنجاه هزار، فروش شصت و پنج هزار، واحد عدد، کدش 0101004»\n" +
        "اول از پنل اتصال بالا به دیتابیس وصل شو.");
    }
    applyDraft(st);
  } catch (err) {
    bubble("error", "وضعیت اولیه بارگذاری نشد: " + err.message);
  }
})();
