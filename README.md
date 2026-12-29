# SQL Server — ساختار پوشه‌ها

دو برنامه در این مخزن هست: برنامهٔ اصلی دیتابیس‌نگار داخل پوشهٔ **`برنامه`** و «دستیار هلو» (ثبت کالا در هلو با چت/ویس و هوش مصنوعی) داخل پوشهٔ **`دستیار هلو`**.

```text
.
├── برنامه/                 ← کل برنامه فعلی (دیتابیس‌نگار SQL Server)
│   ├── app.py                 برنامه اصلی (Flask)
│   ├── run_app.py             نقطهٔ شروع دسکتاپ / نسخهٔ اجرایی
│   ├── run_windows.bat        اجرای آسان در Windows
│   ├── requirements.txt
│   ├── README.md              راهنمای کامل برنامه
│   ├── database/  documentation/  static/  templates/
│   ├── tests/  sql/  scripts/  installer/  packaging/
│   ├── Holoo-Live-Monitor/    زیرپروژهٔ مانیتور زندهٔ هلو
│   └── Holoo-Realtime-Desktop/ زیرپروژهٔ مانیتور بلادرنگ دسکتاپ
└── دستیار هلو/            ← ثبت کالا در دیتابیس هلو با چت/ویس و هوش مصنوعی
    ├── app.py  ai_parser.py  db.py  product_fields.py
    ├── templates/  static/  tests/
    ├── holoo-product-fields-db-map.md   نقشهٔ فیلدهای کالا در ARTICLE
    └── README.md              راهنمای دستیار هلو
```

> برنامهٔ «دستیار هلو» با ویس یا چت، اطلاعات کالا را می‌گیرد، فیلدها را با هوش مصنوعی (محلی، بدون نیاز به کلید) پر می‌کند و بعد از تأیید کاربر در جدول `ARTICLE` هلو ثبت می‌کند؛ اگر در چت بگویی «این کالا را با این مشخصات ثبت کن» خودش ثبت را همان لحظه انجام می‌دهد. دستورالعمل رسمی‌اش (ترکیب دو سند نقشه فیلدهای هلو، نسخه دوم ملاک) در `دستیار هلو/PRODUCT_INSTRUCTIONS.md` است. اتصالش به دیتابیس عین برنامهٔ اصلی است (پیش‌فرض: سرور `.`، دیتابیس `Holoo1`، ورود Windows). جزئیات در [`دستیار هلو/README.md`](دستیار%20هلو/README.md).

## اجرای برنامه

وارد پوشهٔ `برنامه` شوید و مثل قبل اجرا کنید:

- **Windows:** روی `run_windows.bat` دوبار کلیک کنید (محیط مجازی و وابستگی‌ها بار اول خودکار ساخته می‌شوند و مرورگر روی `http://127.0.0.1:5000` باز می‌شود).
- **دستی (PowerShell):**

```powershell
cd "برنامه"
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

راهنمای کامل اتصال به SQL Server، ویرایش اطلاعات و ساخت نسخهٔ نصبی (EXE) در [`برنامه/README.md`](برنامه/README.md) است.

برای «دستیار هلو» وارد پوشهٔ `دستیار هلو` شوید و `run_windows.bat` آن را اجرا کنید (پورت 5005)؛ برای نسخه نصبی ویندوز هم `packaging\build_exe.bat` همان پوشه، فایل اجرایی Portable و (با Inno Setup) فایل `HolooAssistant-Setup.exe` می‌سازد. مثلاً در چت بنویسید یا بگویید: «خودکار نوک مدادی، خرید پنجاه هزار، فروش شصت و پنج هزار، واحد عدد».

## تست‌ها

از داخل پوشهٔ `برنامه`:

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
```
