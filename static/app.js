const $ = (selector) => document.querySelector(selector);

const state = {
  connected: false,
  databases: [],
  database: '',
  tables: [],
  schema: 'dbo',
  table: '',
  page: 1,
  pageSize: 50,
  total: 0,
  columns: [],
  primaryKey: [],
  rows: [],
  editing: null,
  changedOnly: true,
  changedColumns: [],
  activity: [],
};

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[char]));
const valueHtml = (value) => value === null || value === undefined
  ? '<span class="null-value">NULL</span>'
  : esc(value);

const api = async (url, options = {}) => {
  const response = await fetch(url, options);
  let data;
  try {
    data = await response.json();
  } catch {
    data = { error: 'پاسخ برنامه قابل‌خواندن نیست.' };
  }
  if (!response.ok) throw new Error(data.error || `خطای ${response.status}`);
  return data;
};

function msg(element, text, error = false) {
  element.textContent = text;
  element.classList.remove('hidden', 'error', 'success');
  element.classList.add(error ? 'error' : 'success');
}

let toastTimer;
function toast(text, error = false) {
  const element = $('#toast');
  element.textContent = text;
  element.className = `toast ${error ? 'toast-error' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => element.classList.add('hidden'), 3800);
}

$('#auth').onchange = () => {
  document.querySelectorAll('.sql-only').forEach((element) => {
    element.classList.toggle('hidden', $('#auth').value === 'windows');
  });
};

$('#connectForm').onsubmit = async (event) => {
  event.preventDefault();
  const button = $('#connectBtn');
  button.disabled = true;
  button.textContent = 'در حال بررسی…';
  $('#connectMessage').classList.add('hidden');
  try {
    const body = Object.fromEntries(new FormData(event.currentTarget));
    if (body.instance && body.port) {
      throw new Error('پورت و Instance را هم‌زمان وارد نکنید؛ یکی را خالی بگذارید.');
    }
    const data = await api('/api/connect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    state.connected = true;
    state.databases = data.databases;
    $('#connectionBadge').className = 'badge on';
    $('#connectionBadge').textContent = '● متصل';
    $('#serverInfo').textContent = `${data.serverName}  ·  SQL Server ${data.version}`;
    $('#serverInfo').classList.remove('hidden');
    renderDbs();
    msg($('#connectMessage'), `اتصال موفق بود؛ ${data.databases.length} دیتابیس در دسترس است.`);
    toast('اتصال با موفقیت برقرار شد.');
  } catch (error) {
    state.connected = false;
    $('#connectionBadge').className = 'badge off';
    $('#connectionBadge').textContent = '● قطع';
    msg($('#connectMessage'), error.message, true);
  } finally {
    button.disabled = false;
    button.innerHTML = 'تست اتصال <span>←</span>';
  }
};

function renderDbs() {
  const host = $('#dbList');
  host.innerHTML = '';
  state.databases.forEach((name) => {
    const button = document.createElement('button');
    button.className = `db-item ${state.database === name ? 'active' : ''}`;
    button.innerHTML = `<span class="db-symbol">▣</span><span>${esc(name)}</span><span class="chevron">‹</span>`;
    button.onclick = () => loadTables(name);
    host.append(button);
  });
}

async function loadTables(database) {
  state.database = database;
  renderDbs();
  $('#tablePane').classList.remove('hidden');
  $('#tableList').innerHTML = '<div class="placeholder">در حال خواندن ساختار…</div>';
  try {
    const data = await api(`/api/tables?database=${encodeURIComponent(database)}`);
    state.tables = data.tables;
    $('#tableCount').textContent = data.tables.length;
    renderTables();
  } catch (error) {
    $('#tableList').innerHTML = `<div class="error-text">${esc(error.message)}</div>`;
  }
}

function renderTables() {
  const filter = $('#tableSearch').value.toLowerCase();
  const host = $('#tableList');
  host.innerHTML = '';
  state.tables
    .filter((table) => `${table.schema}.${table.name}`.toLowerCase().includes(filter))
    .forEach((table) => {
      const button = document.createElement('button');
      button.className = `table-item ${state.table === table.name && state.schema === table.schema ? 'active' : ''}`;
      button.innerHTML = `<span>▤</span><span class="table-name">${esc(table.name)}<small>${esc(table.schema)}</small></span><span class="row-num">${Number(table.rowCount).toLocaleString('fa-IR')}</span>`;
      button.onclick = () => selectTable(table.schema, table.name);
      host.append(button);
    });
  if (!host.children.length) host.innerHTML = '<div class="placeholder">جدولی پیدا نشد.</div>';
}

$('#tableSearch').oninput = renderTables;
$('#refreshDbs').onclick = () => state.connected && api('/api/databases')
  .then((data) => {
    state.databases = data.databases;
    renderDbs();
  })
  .catch((error) => toast(error.message, true));

async function selectTable(schema, table) {
  state.schema = schema;
  state.table = table;
  state.page = 1;
  state.columns = [];
  state.rows = [];
  state.activity = [];
  state.changedColumns = [];
  $('#welcome').classList.add('hidden');
  $('#tableView').classList.remove('hidden');
  $('#selectedTable').textContent = `${schema}.${table}`;
  $('#crumb').textContent = state.database;
  $('#columnDrawer').classList.add('hidden');
  renderTables();
  renderActivity();
  await Promise.all([loadRows(), loadActivity()]);
}

async function loadRows() {
  const query = new URLSearchParams({
    database: state.database,
    schema: state.schema,
    table: state.table,
    page: state.page,
    pageSize: state.pageSize,
  });
  if (state.changedOnly) query.set('changedOnly', 'true');
  $('#dataTable tbody').innerHTML = '<tr><td colspan="20" class="placeholder">در حال دریافت داده‌ها…</td></tr>';
  try {
    const data = await api(`/api/rows?${query}`);
    state.rows = data.rows;
    state.columns = data.columns;
    state.primaryKey = data.primaryKey;
    state.total = data.total;
    state.changedColumns = data.changedColumns || [];
    renderRows();
  } catch (error) {
    state.rows = [];
    state.columns = [];
    state.total = 0;
    $('#dataTable tbody').innerHTML = `<tr><td class="error-text">${esc(error.message)}</td></tr>`;
  }
}

function updateViewButtons() {
  $('#showAllBtn').classList.toggle('active', !state.changedOnly);
  $('#showChangesBtn').classList.toggle('active', state.changedOnly);
  $('#showAllBtn').setAttribute('aria-pressed', String(!state.changedOnly));
  $('#showChangesBtn').setAttribute('aria-pressed', String(state.changedOnly));
}

function renderRows() {
  const table = $('#dataTable');
  const head = table.querySelector('thead');
  const body = table.querySelector('tbody');
  head.innerHTML = `<tr><th class="row-index">#</th>${state.columns.map((column) => `<th>${esc(column.name)}${column.primaryKey ? ' <i class="key-mark" title="کلید اصلی">◆</i>' : ''}<small>${esc(column.type)}</small></th>`).join('')}</tr>`;

  if (!state.rows.length) {
    const emptyText = state.changedOnly
      ? 'برای این جدول هنوز تغییر ذخیره‌شده‌ای وجود ندارد. برای دیدن همهٔ ستون‌ها، «همه ستون‌ها» را انتخاب کنید.'
      : 'این جدول رکوردی ندارد.';
    body.innerHTML = `<tr><td class="empty-row" colspan="${state.columns.length + 1}">${emptyText}</td></tr>`;
  } else {
    body.innerHTML = state.rows.map((row, index) => `<tr><td class="row-index">${((state.page - 1) * state.pageSize + index + 1).toLocaleString('fa-IR')}</td>${state.columns.map((column) => {
      const value = row[column.name];
      const type = String(column.type || '').toLowerCase();
      const editable = state.primaryKey.length && !column.primaryKey && !column.identity
        && !column.computed && !['timestamp', 'rowversion', 'image', 'binary', 'varbinary'].includes(type)
        && !(typeof value === 'string' && value.startsWith('<binary:'));
      return `<td class="${column.primaryKey ? 'pk-cell' : ''}">${editable ? `<button class="cell-value" data-row="${index}" data-field="${esc(column.name)}" title="برای ویرایش کلیک کنید">${valueHtml(value)}</button>` : valueHtml(value)}</td>`;
    }).join('')}</tr>`).join('');
    body.querySelectorAll('.cell-value').forEach((button) => {
      button.onclick = () => openEdit(Number(button.dataset.row), button.dataset.field);
    });
  }

  $('#rowCount').textContent = state.changedOnly
    ? `${state.total.toLocaleString('fa-IR')} رکورد تغییرکرده · ${state.changedColumns.length.toLocaleString('fa-IR')} ستون تغییرکرده`
    : `${state.total.toLocaleString('fa-IR')} رکورد · ${state.columns.length} فیلد`;
  $('#pageLabel').textContent = `صفحه ${state.page.toLocaleString('fa-IR')} از ${Math.max(1, Math.ceil(state.total / state.pageSize)).toLocaleString('fa-IR')}`;
  $('#prevPage').disabled = state.page <= 1;
  $('#nextPage').disabled = state.page * state.pageSize >= state.total;
  $('#tableNotice').textContent = state.changedOnly
    ? 'حالت «فقط تغییرکرده‌ها»: کلید اصلی و ستون‌های تغییرکرده نمایش داده می‌شوند. برای ویرایش ستون دیگر، حالت «همه ستون‌ها» را انتخاب کنید.'
    : state.primaryKey.length
      ? 'برای ویرایش، روی مقدار خانه کلیک کنید. هر تغییر مستقیماً در SQL Server ذخیره می‌شود.'
      : 'این جدول کلید اصلی ندارد؛ برای جلوگیری از ویرایش اشتباه، ویرایش غیرفعال است.';
  $('#tableMeta').textContent = state.changedOnly
    ? `نمایش فقط آخرین تغییر هر فیلد · ${state.primaryKey.length ? 'کلید اصلی: ' + state.primaryKey.join(', ') : 'بدون کلید اصلی'}`
    : `${state.primaryKey.length ? 'کلید اصلی: ' + state.primaryKey.join(', ') : 'بدون کلید اصلی'} · ترتیب بر اساس کلید اصلی`;
  updateViewButtons();
}

function setChangedOnly(value) {
  if (state.changedOnly === value) return;
  state.changedOnly = value;
  state.page = 1;
  loadRows();
}

$('#showAllBtn').onclick = () => setChangedOnly(false);
$('#showChangesBtn').onclick = () => setChangedOnly(true);
$('#prevPage').onclick = () => {
  if (state.page > 1) {
    state.page -= 1;
    loadRows();
  }
};
$('#nextPage').onclick = () => {
  if (state.page * state.pageSize < state.total) {
    state.page += 1;
    loadRows();
  }
};
$('#pageSize').onchange = () => {
  state.pageSize = Number($('#pageSize').value);
  state.page = 1;
  loadRows();
};

$('#schemaBtn').onclick = async () => {
  const drawer = $('#columnDrawer');
  if (!drawer.classList.contains('hidden')) {
    drawer.classList.add('hidden');
    return;
  }
  try {
    const data = await api(`/api/columns?database=${encodeURIComponent(state.database)}&schema=${encodeURIComponent(state.schema)}&table=${encodeURIComponent(state.table)}`);
    drawer.innerHTML = `<div class="schema-head"><b>ساختار ${esc(state.schema)}.${esc(state.table)}</b><span>${data.columns.length} ستون</span></div><div class="schema-grid">${data.columns.map((column) => `<div class="schema-col"><b>${esc(column.name)}</b><span>${esc(column.type)}${column.maxLength > 0 && column.maxLength < 8000 ? `(${column.maxLength})` : ''}</span><small>${column.primaryKey ? 'کلید اصلی · ' : ''}${column.nullable ? 'NULL مجاز' : 'اجباری'}${column.identity ? ' · Identity' : ''}${column.computed ? ' · محاسباتی' : ''}</small></div>`).join('')}</div>`;
    drawer.classList.remove('hidden');
  } catch (error) {
    toast(error.message, true);
  }
};

async function loadActivity() {
  if (!state.database || !state.table) return;
  const query = new URLSearchParams({
    database: state.database,
    schema: state.schema,
    table: state.table,
  });
  try {
    const data = await api(`/api/activity?${query}`);
    state.activity = data.activities || [];
    renderActivity();
  } catch (error) {
    state.activity = [];
    renderActivity(error.message);
  }
}

function renderActivity(error = '') {
  const body = $('#activityBody');
  $('#activityCount').textContent = error ? '' : `${state.activity.length.toLocaleString('fa-IR')} تغییر اخیر`;
  if (error) {
    body.innerHTML = `<tr><td colspan="7" class="error-text">${esc(error)}</td></tr>`;
    return;
  }
  if (!state.activity.length) {
    body.innerHTML = '<tr><td colspan="7" class="empty-row">هنوز تغییری برای این جدول ثبت نشده است. فقط آخرین مقدار هر فیلد در این فهرست می‌ماند.</td></tr>';
    return;
  }
  body.innerHTML = state.activity.map((item) => `<tr><td>${esc(item.time)}</td><td>${esc(item.database)} · ${esc(item.schema)}.${esc(item.table)}</td><td>${esc(item.keyDisplay || item.key)}</td><td><b>${esc(item.field)}</b></td><td>${valueHtml(item.old)}</td><td>${valueHtml(item.new)}</td><td>${esc(item.description)}</td></tr>`).join('');
}

async function clearActivityHistory() {
  if (!window.confirm('فقط نمایش تاریخچه و گزارش برنامه پاک شود؟ هیچ داده‌ای از SQL Server حذف نمی‌شود.')) return;
  const button = $('#clearActivity');
  button.disabled = true;
  try {
    await api('/api/activity/clear', { method: 'POST' });
    state.activity = [];
    renderActivity();
    if (state.changedOnly) await loadRows();
    toast('نمایش تاریخچه پاک شد؛ داده‌های دیتابیس دست‌نخورده ماند.');
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
}
$('#clearActivity').onclick = clearActivityHistory;

function openEdit(index, field) {
  const row = state.rows[index];
  state.editing = { row, field };
  $('#editTitle').textContent = field;
  $('#editContext').textContent = `${state.database} · ${state.schema}.${state.table} · ${state.primaryKey.map((key) => `${key} = ${row.__key[key]}`).join(' / ')}`;
  $('#newValue').value = row[field] === null ? '' : row[field];
  $('#newValue').dataset.wasNull = row[field] === null ? '1' : '0';
  $('#editDescription').value = '';
  $('#editError').classList.add('hidden');
  $('#editModal').classList.remove('hidden');
  $('#newValue').focus();
}

function closeModal() {
  $('#editModal').classList.add('hidden');
  state.editing = null;
}
$('#modalClose').onclick = closeModal;
$('#cancelEdit').onclick = closeModal;
$('#editModal').onclick = (event) => {
  if (event.target.id === 'editModal') closeModal();
};

$('#saveEdit').onclick = async () => {
  if (!state.editing) return;
  const description = $('#editDescription').value.trim();
  if (!description) {
    msg($('#editError'), 'شرح تغییر را وارد کنید.', true);
    return;
  }
  const { row, field } = state.editing;
  const wasNull = $('#newValue').dataset.wasNull === '1';
  const raw = $('#newValue').value;
  let value = wasNull && raw === '' ? null : raw;
  const column = state.columns.find((item) => item.name === field);
  const type = String(column.type || '').toLowerCase();
  if (value !== null && ['tinyint', 'smallint', 'int', 'bigint', 'decimal', 'numeric', 'float', 'real', 'money', 'smallmoney'].includes(type)) {
    if (!value.trim() || Number.isNaN(Number(value))) {
      msg($('#editError'), 'برای این فیلد باید مقدار عددی معتبر وارد کنید.', true);
      return;
    }
  } else if (value !== null && type === 'bit') {
    if (!['0', '1', 'true', 'false'].includes(value.toLowerCase())) {
      msg($('#editError'), 'مقدار bit باید 0 یا 1 باشد.', true);
      return;
    }
    value = ['1', 'true'].includes(value.toLowerCase());
  }

  const button = $('#saveEdit');
  button.disabled = true;
  button.textContent = 'در حال ذخیره…';
  try {
    await api('/api/update', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        database: state.database,
        schema: state.schema,
        table: state.table,
        field,
        key: row.__key,
        value,
        description,
      }),
    });
    closeModal();
    await Promise.all([loadRows(), loadActivity()]);
    toast('تغییر ذخیره شد؛ فقط آخرین مقدار این فیلد در فهرست تغییرات می‌ماند.');
  } catch (error) {
    msg($('#editError'), error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = 'ذخیره در دیتابیس';
  }
};
