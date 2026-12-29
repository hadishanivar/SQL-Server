# نقشه فیلدها و دکمه‌های بخش «کالا» در هلو و اثر آن‌ها در دیتابیس

آخرین آزمایش: ۱۴۰۵/۱۰/۰۸ (۲۰۲۶-۱۲-۲۹)
شرکت: «Pen III 600» — کد Holoo_Code = 00044 — نسخه 9.6
کالای آزمایش: کد داخلی `0101004` با کد نمایشی `0101099` (نام: TestProduct 1099) — بعد از آزمایش حذف شد.
کالای مرجع قبلی: `0101003` (کالاي نمونه)

روش آزمایش: همه‌ی مقادیر با **تایپ واقعی از صفحه‌کلید** (کلیک روی کادر، Ctrl+A، تایپ، Tab) وارد شد، نه با SetValue ابزار خودکار. بعد از ذخیره، ردیف `ARTICLE` و جدول‌های دیگر با sqlcmd خوانده شد.

> اصلاح مهم نسبت به نسخه‌ی قبلی این سند: در نسخه‌ی قبلی چند فیلد «ذخیره نشد (۰ ماند)» علامت خورده بود. علت آن روش ابزار خودکار بود (SetValue مقدار را در کنترل می‌نوشت ولی رویدادهای دلفی را اجرا نمی‌کرد). با تایپ واقعی، همان فیلدها **درست ذخیره می‌شوند**. پس فرض «صفر یا NULL» اشتباه بود.

---

## 1) دیتابیس و اتصال

| مورد | مقدار |
|---|---|
| فایل دیتابیس | `D:\TNC Software\Holoo\Server\DataSql\Data1\Holoo_Data.MDF` |
| نام دیتابیس | `Holoo1` |
| سرور | `.` (همین کامپیوتر) |
| احراز هویت | Windows Authentication |
| دستور | `"C:\Program Files\Microsoft SQL Server\100\Tools\Binn\sqlcmd" -S . -E -d Holoo1` |

جدول اصلی کالا: `ARTICLE` (۱۵۶ ستون). جدول‌های مرتبط که در این آزمایش دیده شد: `ArticlePrice`، `HLOPictures`، `COMMENT`، `MSETUP2`، `UNIT`، `ART_AVAL`.

---

## 2) پنجره «ليست كالاها و خدمات» (دکمه کالا)

بعد از زدن دکمه «کالا» در صفحه اصلی باز می‌شود (HWND جدا، عنوان «ليست كالاها و خدمات»).

### ستون‌های جدول
ردیف، کد کالا، نام کالا، قیمت میانگین، آخرین قیمت خرید، قیمت فروش، توضیحات.
ستون «کد کالا» در این جدول **A_Code_C** را نشان می‌دهد (کد نمایشی)، نه `A_Code`.

### دکمه‌ها و کنترل‌ها

| کنترل | محل | کاری که می‌کند | اثر در دیتابیس |
|---|---|---|---|
| تیک/تب «کالا» / «خدمات» | بالا-راست | لیست را بین کالا و خدمات عوض می‌کند | ندارد |
| «گروه اصلي» (کمبوباکس) | بالا-راست | فیلتر گروه اصلی؛ در نمونه: «خدمات / آخرین کد کالا (0101099)» | ندارد |
| «گروه فرعي» (کمبوباکس) | بالا-راست | فیلتر گروه فرعی | ندارد |
| «مرتب سازي» (چک‌باکس) | بالا-چپ | مرتب‌سازی لیست | ندارد |
| کادرهای جستجوی «کد» و «نام» (پایین-راست) | پایین | جستجو در لیست | ندارد |
| آیکن ذره‌بین هر ردیف / دوبار کلیک روی ردیف | روی ردیف | پنجره «جستجوي كالا» (انتخاب کالا با گرید و دکمه «اين») | ندارد |
| آیکن مداد هر ردیف | روی ردیف | فرم «اصلاح کالا» (ویرایش کالا) | با ذخیره: `ARTICLE` و جدول‌های وابسته |
| آیکن سطل قرمز هر ردیف | انتهای ردیف انتخاب‌شده | پیام تأیید: «پیغام شماره : ۴۷۶ — آیا از حذف كالاي "..." مطمئن هستید؟» | **حذف فیزیکی** (پایین‌تر توضیح داده شد) |
| دکمه سبز «+» | پایین-راست | فرم «معرفي کالا» (کالای جدید) | ردیف جدید در `ARTICLE` |
| دکمه «ooo» (امکانات) | پایین-چپ | منوی ۷ گزینه‌ای (زیر) | — |
| فلش برگشت (خروج) | پایین-چپ | بستن لیست | ندارد |
| دو آیکن کنار «+» (چرخ‌دنده/تنظیمات و درخت گروه‌ها) | پایین-راست | تنظیمات لیست و نمایش درختی گروه‌ها — **آزمایش نشد** | — |

### منوی «امکانات» (ooo) — عنوان‌ها (عملکرد هر گزینه آزمایش نشد)
1. حذف/اضافه ستون‌ها
2. جستجوي كالا (F3)
3. کدهاي يک کالا
4. تغيير قيمت کالاها به صورت کلي
5. ورود ليستي قيمت فروش/خريد کالاها
6. ورود درصد عوارض و ماليات کالاها به صورت كلي
7. ورود درصد فروشي کالاها بصورت كلي

---

## 3) فرم «معرفي کالا» / «اصلاح کالا»

### دکمه‌های ثابت فرم

| دکمه | محل | کار |
|---|---|---|
| کلید سبز/قرمز (سوئیچ بالا-وسط) | بالای پنل «مشخصات اصلي» | **وضعیت فعال/غیرفعال کالا**: سبز = فعال (`IsActive=1`)، قرمز = غیرفعال (`IsActive=0`) — تست شد |
| «تاييد» (تیک سبز) | پایین-راست | ذخیره در دیتابیس |
| «خروج» (فلش برگشت) | پایین-چپ | بستن فرم بدون ذخیره‌ی تغییرات ذخیره‌نشده |
| «امکانات» (ooo) | پایین-چپ | منوی «شماره سریال» (Ctrl+S) و «سفارش توليد» — پنجره‌های مرتبط را باز می‌کند (آزمایش نشد) |
| «+» زیر کادر توضیحات | پایین کادر توضیحات | آزمایش نشد |

### تب «مشخصات فني»

| فیلد در فرم | ستون در ARTICLE | مقدار آزمایش |
|---|---|---|
| مشخصات فني ۱ (راست‌ترین) | `Other1` | S1-1099 |
| مشخصات فني ۲ | `Other2` | S2-1099 |
| مشخصات فني ۳ (چپ‌ترین) | `Other3` | S3-1099 |
| مشخصات فني ۴ | `Other4` | S4-1099 |
| مشخصات فني ۵ | `Other5` | S5-1099 |
| مشخصات فني ۶ | `Other6` | S6-1099 |
| مشخصات فني ۷ | `Other7` | S7-1099 |
| مشخصات فني ۸ | `Other8` | S8-1099 |
| مشخصات فني ۹ | `Other9` | S9-1099 |
| مشخصات فني ۱۰ | `Other10` | S10-1099 |
| مدل | `Model` | Model1099 |
| سازنده | `A_Country` | MakeCo1099 |
| مکان | `Place` | Place1099 |
| تاریخ (سال/ماه/روز) | `Finish_Date` | 1405/11/09 ← در DB: 2027-01-29 |
| توضیحات (پنل راست) | `Attribute` | Test desc 1099 |

نکته‌ی ترتیب: در فرم، ردیف اول سه ستون دارد؛ راست = مشخصات فني ۱، وسط = ۲، چپ = ۳. ردیف‌های بعد ۴..۶ و ۷..۹. ردیف آخر: راست = ۱۰، وسط = مدل، چپ = تاریخ. ردیف زیر آن: راست = سازنده، وسط = مکان.

نکته‌ی تاریخ: تاریخ پیش‌فرض فرم روز جاری شمسی است (۱۴۰۵/۱۰/۰۸). این تاریخ به `Finish_Date` (datetime میلادی) ذخیره می‌شود.

نکته‌ی فارسی: `Other7` تا `Other10` از نوع varchar هستند و `Other1` تا `Other6` از نوع nvarchar. در آزمایش قبلی، فارسی در Other1..10 از طریق برنامه به `?` تبدیل شد؛ برای متن فارسی مطمئن، یا انگلیسی بنویسید یا با SQL و پیشوند `N` بنویسید. `Place` (varchar) فارسی را درست نگه داشت.

### دکمه‌ها و دیالوگ‌های تب مشخصات فني

| دکمه | پنجره/دیالوگ باز شده | اثر در دیتابیس (تست‌شده) |
|---|---|---|
| «+ مشخصات فني» (قرمز) | دیالوگ «مشخصات فني» با ردیف‌های لیستی و ستون «مشخصات فني» + تا ۵ ردیف؛ سطل قرمز برای حذف ردیف؛ ✓ برای ذخیره؛ فلش برای بستن | ذخیره در جدول **`COMMENT`**: `Comment`=متن، `Fac_Code`=NULL، `Fac_Type`=''، `TypeComment`=3، `UserCodeInc`=-1، `CanEditCommentKartabl`=1، `Sanad_code`=NULL، `M_Code`=1 (شماره ردیف؛ کد کالا نیست). این ردیف بعد از حذف کالا باقی ماند. به فیلدهای Other1..10 ربطی نداشت. |
| مداد «اصلاح عناوين مشخصات فني» | دیالوگ ۱۰ ردیفی «عنوان فعلي / عنوان جديد» | ذخیره در جدول **`MSETUP2`**، ردیف‌های `Name` = `ArtLableOther1` ... `ArtLableOther10`، ستون `String`. **این عناوین سراسری است برای همه‌ی کالاها**، نه مخصوص یک کالا. (در آزمایش، عنوان ۱ به TitleA تغییر کرد و بعد به «مشخصات فني 1» برگشت؛ عنوان ۲ هم درست برگشت.) |
| «تصاوير» — دکمه «+» | پنجره «انتخاب عكس» (فیلتر: bmp, jpg, Jpeg, png) | تصویر در جدول **`HLOPictures`** ذخیره می‌شود: `Code` = `A_Code` کالا، `Type` = 1، `PicturePath` = مسیر کامل فایل انتخابی، `Picture` = تصویر (نوع image)، `image_src` = 'H'. ستون‌های `ARTICLE.PicturePath` و `ARTICLE.Picture` خالی/NULL ماندند. |
| آیکن‌های زیر «تصاوير» (چرخش/سطل/فلش‌ها) | مدیریت تصاویر کالا | «سطل» تصویر را از `HLOPictures` حذف می‌کند؛ فلش‌ها تصویر قبلی/بعدی؛ **دقیق آزمایش نشد** |

### تب «مشخصات مالي»

| فیلد در فرم | ستون در ARTICLE | مقدار آزمایش |
|---|---|---|
| حداقل فروش | `MinPrice` | 40000 |
| حداکثر فروش | `MaxPrice` | 70000 |
| درصد فروش | `DarsadForush` | 15 |
| فروش به ارز | `Sel_Dollar` | 3 |
| خرید به ارز | `Buy_Dollar` | 2 |
| درصد واسطه | `DarsadPorsant` | 5 |
| شناسه کالا/خدمت | `A_codeIdTax` | TAX-1099 |
| نوع کالا/خدمات (گزارش فصلي) — کمبوباکس | ستون نامشخص (احتمالاً `Res_ArtTypeId` یا مشابه) — **تست تغییر انجام نشد**؛ مقدار پیش‌فرض «ساير کالا ها»؛ `TypeArt` روی ۱۲ (کالای عادی) ماند | |

نکته‌ی مهم: «درصد فروش» به ستون **`DarsadForush`** می‌رود، نه `DarsadTakhfif`. «درصد واسطه» به **`DarsadPorsant`** می‌رود، نه `FewTakhfif`. ستون‌های `DarsadTakhfif` و `FewTakhfif` در این فرم پر نشدند و ۰ ماندند (محل پر شدنشان در این فرم پیدا نشد).

### تب «مشخصات تنظيمي» (کارتن)

| فیلد در فرم | ستون در ARTICLE | مقدار آزمایش |
|---|---|---|
| کد (کارتن) | `Karton_Code` | K1099 |
| موجودي (کارتن) | `Exist2` (بر اساس مقایسه؛ مقدار ۱۵ در DB) | 15 |
| قیمت فروش (کارتن) | `KartonSelPrice` | 38000 |
| تعداد در هر کارتن | `Karton` | 12 |
| استفاده اجباري از سريال (چک‌باکس) | `SerialUsage` | 1 (تیک خورده) |

### تب «هزينه حمل»

| فیلد در فرم | ستون در ARTICLE | مقدار آزمایش |
|---|---|---|
| تیک «هزينه حمل» | `Include_HazHaml` | 1 |
| روش محاسبه (ريالي / درصدي) | احتمالاً `TypePay`؛ با انتخاب «درصدي» مقدار `TypePay=0` شد (مقدار ريالي در تست جداگانه دیده نشد) | درصدي |
| مبلغ (محاسبه بصورت) | `PricePay` | 5000 |
| «محاسبه در فاكتور» (رادیو): وابسته به تعداد كالا / بصورت كلي / وابسته به تعداد كارتن | `HazArtSelect` — با انتخاب «بصورت كلي» مقدار ۱ شد | بصورت كلي |

فیلدهای این تب تا وقتی تیک «هزينه حمل» زده نشود، غیرفعال (خاکستری) هستند.

### پنل «مشخصات اصلي» (همه‌ی تب‌ها، سمت راست)

| فیلد در فرم | ستون در ARTICLE | مقدار آزمایش |
|---|---|---|
| نام کالا | `A_Name` | TestProduct 1099 |
| کد کالا | `A_Code_C` (نمایشی) — ببینید بخش ۶ | 0101099 |
| قیمت فروش | `Sel_Price` | 51750 (محاسبه شد؛ پایین‌تر) |
| میانگین قیمت خرید | `Buy_Price` | 55000 |
| قیمت خرید | `FixedBuy_Price` | 50000 |
| آخرین قیمت خرید | `EndBuy_Price` | 45000 |
| تعداد | `Exist` | 7 |
| واحد | `VahedCode` (کلید جدول `UNIT`) | 1 = عدد (از پنجره انتخاب واحد) |
| حداکثر مقدار | `A_Max` | 20 |
| حداقل مقدار | `A_Min` | 5 |
| عوارض | `scot` | 3 |
| مالیات | `Levy` | 1010 (در تست، مقدار قبلی ۱۰ با تایپ ۱۰ شد ۱۰۱۰) |
| توضیحات | `Attribute` | Test desc 1099 |

### واحد کالا
کلیک در کادر/فلش «واحد» یک لیست کشویی باز می‌کند: ستون «عدد» و «عنوان» با ردیف‌های انتخاب واحد + دکمه‌های «عدم تخصيص X» (حذف واحد)، «تخصيص بيش از يک واحد +» (چند واحد) و «واحد جديد +». انتخاب ردیف «عدد» مقدار `VahedCode=1` را می‌گذارد. جدول `UNIT` واحدها را نگه می‌دارد.

### محاسبه خودکار قیمت فروش
با وارد کردن «قیمت خرید» ۵۰۰۰۰، «آخرین قیمت خرید» ۴۵۰۰۰، «درصد فروش» ۱۵ و ... قیمت فروش به‌طور خودکار از ۶۵۰۰۰ به **۵۱٬۷۵۰** تغییر کرد (= ۴۵٬۰۰۰ × ۱٫۱۵). یک دکمه «+» کنار «قیمت فروش» و «قیمت خرید» هست (جزئیات کارکردش آزمایش نشد).

### جدول `ArticlePrice` (تاریخچه قیمت)
هنگام ذخیره‌ی فرم، یک ردیف در `ArticlePrice` ساخته/به‌روز شد:
`ID` (خودکار)، `A_Code`=0101004، `SelID`=1، `Sel_Price`=51750، `PoshakID`=0، `ModifyDate`=زمان تغییر، `Min_Price`، `Max_Price`، `TakhfifRialy`=0، `DarsadTakhfif`=0، `Buy_ID`=0.
با حذف کالا، ردیف `ArticlePrice` هم حذف شد.

---

## 4) ذخیره: چه جدول‌هایی تغییر می‌کنند
با ذخیره فرم «اصلاح کالا» (ردیاب user_updates در `sys.dm_db_index_usage_stats`):
- `ARTICLE` (قطعاً)
- `ArticlePrice` (تاریخچه قیمت)
- `HLOPictures` (فقط وقتی تصویر اضافه شده)
- جدول‌های دیگر هم در آن بازه update شدند: `AB_CATCH`، `ABAILPRE`، `BILDAVAL`، `BILDEND`، `FACTART`، `RQDETAIL` (احتمالاً تریگرها یا کش‌های برنامه؛ دلیلش بررسی نشد).

## 5) حذف کالا
با سطل قرمز و تأیید پیام ۴۷۶:
- ردیف `ARTICLE` **حذف فیزیکی** شد (نه `Delete=1`).
- ردیف `HLOPictures` کالا حذف شد.
- ردیف‌های `ArticlePrice` کالا حذف شدند.
- ردیف `COMMENT` (مشخصات فني اضافه‌شده) **باقی ماند**.
- `A_Code` و `A_Code_C` آزاد شدند.

## 6) کد کالا: تفاوت `A_Code` و `A_Code_C`
- `A_Code` کلید داخلی و غیرقابل تغییر است (برای کالای جدید خودکار ساخته می‌شود: بعد از 0101003 شد 0101004).
- `A_Code_C` همان «کد کالا» است که کاربر می‌بیند و در لیست کالاها نمایش داده می‌شود. برای کالای جدید، هر چه در کادر «کد کالا» تایپ شد در `A_Code_C` ذخیره شد (0101099) و `A_Code` عدد خودکار 0101004 گرفت.
- در کالاهای قبلی: 0101002 → `A_Code_C`='TEST-001'؛ 0101003 → هر دو 0101003؛ 0101001 → `A_Code_C` خالی.
- در لیست، جستجو و فرم، «کد کالا» = `A_Code_C` است.

## 7) پیش‌فرض‌های کالای جدید: ۰ در برابر NULL و تاریخ‌ها
هنگام ساخت کالای جدید (قبل از پر کردن فرم)، برنامه خودش بعضی ستون‌ها را ۰ یا ۱ یا ۳۰ می‌گذارد و بعضی را NULL می‌گذارد. این خیلی مهم است: **این‌ها ۰ هستند نه NULL** و نباید NULL گذاشته شوند.

ستون‌هایی که برنامه برای کالای جدید مقدار می‌دهد (بر اساس مشاهده‌ی ردیف 0101004):
- مقدار ۰: `Buy_Price` (بعداً 55000)، `EndBuy_Price` (بعداً 45000)، `Exist` (بعداً 7)، `Exist2` (بعداً 15)، `A_Min` (بعداً 5)، `A_Max` (بعداً 20)، `FewTakhfif`، `DarsadTakhfif`، `KartonSelPrice` (بعداً 38000)، `scot` (بعداً 3)، `SelectOrNo`، `SerialUsage` (بعداً 1)، `Type_Anbar_C`، `TypePay`، `PricePay` (بعداً 5000)، `HazArtSelect` (بعداً 1)، `Mekhrajkar`، `Javahersaz`، `Abkari_Ojrat`، `Sakht_Ojrat`، `IsAbkari`، `IsSakht`، `PriceTakhfif`، `WeightUnit`، `Choice`، `ParchehClcType`، `WebId`، `Synced`، `SendToSite`، `Forosh_Ojrat`، `CheckSize`، `A_MinReq`، `A_MaxReq`، `Sigar_Levy`، `Sigar_Scot`، `First_Weight`، `EshantionCount`، `FixedBuy_Price` (بعداً 50000)، `Tool`، `Ghotr`، `PLUNo`
- مقدار ۱: `Include_Tax`، `ReqRadifForAhan`، `UseInPortable`، `ArtForKiosk`، `IsActive`
- مقدار ۳۰: `TimeService`
- مقدار ۱۲: `TypeArt`
- شمارنده: `IncField` (به‌ازای هر کالای جدید ۱ زیاد می‌شود؛ برای 0101004 شد ۵)
- تاریخ: `Creation_Date` و `Endeditdate` = زمان ساخت/آخرین ویرایش

ستون‌هایی که برای کالای جدید NULL ماندند (۷۰ ستون — نه ۰):
`FirstBuy_Price`, `Sel_Price2..Sel_Price10`, `Moddat`, `Weight2`, `First_exist`, `First_exist2`, `Exist_Mandeh`, `Delete`, `HlpFieldL`, `Basteh`, `MyBuy_Price`, `weight`, `Hajm`, `User_Price`, `State`, `ToolArzType`, `Res_ArtTypeId`, `ANegative_Sel`, `DarsadForush2..DarsadForush10`, `Diamond`, `DiamondPrice`, `Emerald`, `emeraldPrice`, `Platinum`, `PlatinumPrice`, `Ruby`, `RubyPrice`, `Saphire`, `SaphirePrice`, `Silver`, `SilverPrice`, `Pearl`, `PearlPrice`, `Turqouise`, `TurqouisePrice`, `Other`, `OtherPrice`, `TolidNum`, `Picture`, `Gold`, `GoldPrice`, `j_Code`, `j_Ojrat`, `M_Code`, `M_Ojrat`, `Comment2`, `FromModatDate`, `ToModatDate`, `EXPDate`, `ComputerName`, `arz`, `FirstWeight`, `LastWeight`, `ArtScaleNo`
و ستون‌های متنی مثل `A_Country`/`Attribute`/`Model`/`Place`/`Other*`/`Karton_Code` که قبل از پر شدن، خالی (`''`) یا NULL هستند.

نکته: ستون‌های `Delete` و `State` و `ToolArzType` و `HlpFieldL` و... در رکورد جدید NULL ماندند (نه ۰). برای همین اگر بعداً با SQL رکورد می‌سازید، باید همین الگو را رعایت کنید: «۰هایی که برنامه ۰ می‌گذارد» و «NULLهایی که برنامه NULL می‌گذارد».

## 8) مقادیر ذخیره‌شده‌ی نهایی کالای آزمایشی 0101004 (قبل از حذف)
```
A_Code=0101004, A_Code_C=0101099, A_Name=TestProduct 1099
A_Country=MakeCo1099, Model=Model1099, Place=Place1099, Attribute=Test desc 1099
Other1..Other10 = S1-1099 .. S10-1099
Finish_Date=2027-01-29, MinPrice=4000040000*, MaxPrice=7000070000*,
DarsadForush=15, Sel_Dollar=3, Buy_Dollar=2, DarsadPorsant=5, A_codeIdTax=TAX-1099,
Karton_Code=K1099, Karton=12, KartonSelPrice=38000, Exist2=15, SerialUsage=1,
Include_HazHaml=1, TypePay=0, PricePay=5000, HazArtSelect=1,
VahedCode=1, Buy_Price=55000, FixedBuy_Price=50000, EndBuy_Price=45000,
Sel_Price=51750, Exist=7, A_Min=5, A_Max=20, Levy=1010, scot=3,
Creation_Date=2026-12-29 11:10:47, Endeditdate=2026-12-29 11:33:27
```
`HLOPictures`: ID=1, Code=0101004, Type=1, PicturePath=C:\Users\...\holoo_crop.png, image_src='H'
`COMMENT`: M_Code=1, Comment=SpecRow1, Fac_Code=NULL, Fac_Type='', TypeComment=3, UserCodeInc=-1, CanEditCommentKartabl=1
`ArticlePrice`: ID=3, A_Code=0101004, SelID=1, Sel_Price=51750, Min_Price=4000040000*, Max_Price=7000070000* ...

* این دو عدد ۴۰۰۰۴۰۰۰۰ و ۷۰۰۰۰۷۰۰۰۰ درست نیستند و خطای تست‌اند: چون در تست دو بار پشت سر هم ۴۰۰۰۰ و ۷۰۰۰۰ تایپ شد و کادر «حداقل/حداکثر فروش» به‌جای جایگزینی، عدد جدید را به قبلی چسباند. عدد نهایی درست همان ۴۰۰۰۰ و ۷۰۰۰۰ است (مثل `0101003` که MinPrice=60000 و MaxPrice=70000 دارد). پس برنامه باید مقدار را جایگزین کند، نه اضافه کند. این نکته در سند است تا برنامه‌نویس اشتباه نکند.

## 9) کالای 0101003 (از آزمایش قبلی) — خلاصه
- `Model`=Pen III 600، `A_Country`=TNC، `Place`=انبار مرکزي، `Attribute`=Sample product for field test
- `Other1..Other10`=White, Plastic, Medium, Iran, 12 Months, PN-600, Series III, ISO 9001, 20 g, Box of 12
- `MinPrice`=60000، `MaxPrice`=70000، `Karton_Code`=C600، `Finish_Date`=2026-12-28
- `Sel_Price`=65000، `FixedBuy_Price`=50000، `Levy`=10، `scot`=0، `VahedCode`=1، `IncField`=4، `TypeArt`=12

## 10) دستورهای آماده SQL

خواندن کامل رکورد کالا (به‌صورت ستون=مقدار):
```sql
DECLARE @s nvarchar(max)='';
SELECT @s = @s + 'SELECT ''' + name + ''' c, CAST([' + name + '] AS nvarchar(200)) v FROM ARTICLE WHERE A_Code=''0101003'' UNION ALL '
FROM sys.columns WHERE object_id=OBJECT_ID('dbo.ARTICLE');
SET @s = LEFT(@s, LEN(@s)-10); EXEC(@s);
```

دیدن تفاوت ۰ و NULL:
```sql
SELECT
  SUM(CASE WHEN [Delete] IS NULL THEN 1 ELSE 0 END) AS deletenull,
  ISNULL([Exist],0) AS Exist, ISNULL([Exist2],0) AS Exist2
FROM ARTICLE WHERE A_Code='0101003';
```

دیدن عنوان‌های مشخصات فني (سراسری):
```sql
SELECT Name, String FROM MSETUP2 WHERE Name LIKE 'ArtLableOther%';
```

دیدن تصاویر کالا:
```sql
SELECT ID, Code, Type, PicturePath, image_src, LEN(CAST(Picture AS varbinary(max))) AS pic_len FROM HLOPictures;
```

دیدن تاریخچه قیمت:
```sql
SELECT * FROM ArticlePrice WHERE A_Code='0101003' ORDER BY ID DESC;
```

## 11) نکات کلیدی
1. نام فیلدهای فارسی با نام ستون‌ها فرق دارد؛ جدول‌های بخش‌های ۳ و ۴ نقشه‌ی تأییدشده است.
2. «درصد فروش» = `DarsadForush` و «درصد واسطه» = `DarsadPorsant`. `DarsadTakhfif` و `FewTakhfif` در این فرم دست نمی‌خورند.
3. «کد کالا» = `A_Code_C`؛ `A_Code` کلید داخلی خودکار است.
4. تصاویر در `HLOPictures` ذخیره می‌شوند، نه در ستون‌های `ARTICLE.PicturePath/Picture`.
5. عنوان‌های مشخصات فني در `MSETUP2` (سراسری) ذخیره می‌شوند.
6. دکمه «+ مشخصات فني» در `COMMENT` ذخیره می‌کند.
7. سوئیچ سبز/قرمز بالای فرم = `IsActive`.
8. حذف از لیست، ردیف `ARTICLE` و `HLOPictures` و `ArticlePrice` را فیزیکی حذف می‌کند.
9. برای ذخیره‌ی درست فیلدها باید با تایپ واقعی و Tab وارد کنید؛ SetValue ابزار خودکار برای این فرم کافی نیست.
10. مقادیر ۰ و NULL در رکورد جدید طبق بخش ۷ است؛ ۰ را NULL نگذارید.

## 12) بخش‌هایی که در این آزمایش تست نشد
- گزینه‌های منوی «امکانات» (ooo) در لیست کالاها (۷ گزینه‌ی بخش ۲)
- «شماره سریال» و «سفارش توليد» در منوی «امکانات» فرم کالا
- دکمه «+» زیر توضیحات در فرم کالا
- آیکن‌های چرخش/حذف تصویر
- کمبوباکس «نوع کالا/خدمات» در تب مالی
- کمبوباکس «روش» هزینه حمل با مقدار «ريالي» (برای مقایسه TypePay)
- دکمه‌های چرخ‌دنده/درخت گروه‌ها در پایین-راست لیست
- ART_AVAL (اطلاعات اول دوره): جدول خالی است (۰ ردیف)؛ فرم آن آزمایش نشد.

---

## 13) جدول `ART_AVAL` (اطلاعات اول دوره) — بدون تغییر
ستون‌ها: `A_Code`, `Art_Name`, `Model`, `Exist`, `First_Exist`, `First_Exist_Old`, `Buy_Price`, `FirstBuy_Price`, `FirstBuy_Price_Old`, `Sel_Price`, `A_Code_C`. در این آزمایش ۰ ردیف داشت و دست‌نخورده ماند.

---

## 14) پیوست ساخت برنامه: ساختار کامل جدول‌های لازم برای «ثبت کالا»

این بخش با پرس‌وجوی مستقیم از `INFORMATION_SCHEMA` و `sys` دیتابیس Holoo1 در تاریخ ۱۴۰۵/۱۰/۰۸ استخراج شده است. برای نوشتن برنامه‌ای که کالا را مستقیم در دیتابیس ثبت کند، همین بخش ملاک است.

### 14-1) کلیدها و ایندکس‌های جدول ARTICLE
| نام | نوع | یکتا؟ | ستون‌ها |
|---|---|---|---|
| `PK_ARTICLE` | CLUSTERED (کلید اصلی) | بله | `A_Code` |
| `ArtCode_C` | NONCLUSTERED | خیر | `A_Code_C` |
| `A_N` | NONCLUSTERED | خیر | `A_Name` |
| `Name_Model` | NONCLUSTERED | خیر | `A_Name`, `Model` |

- هیچ trigger، check constraint یا foreign key روی `ARTICLE` وجود ندارد.
- «کد کالا» (`A_Code_C`) **یکتا نیست**؛ فقط ایندکس معمولی دارد. پس برنامه باید خودش تکراری نبودن `A_Code_C` را چک کند (برنامه هلو هم ظاهراً همین کار را می‌کند).
- `IncField` ستون **IDENTITY** است (خودکار زیاد می‌شود). برنامه نباید برای آن مقدار بدهد و نباید آن را آپدیت کند.
- `A_Code` کلید اصلی است، `varchar(7)`، NOT NULL، بدون پیش‌فرض و بدون IDENTITY. برنامه باید خودش بسازد.

### 14-2) ستون‌هایی که برنامه هنگام INSERT باید بدهد یا مراقبشان باشد
- تنها ستونی که NOT NULL است و پیش‌فرض ندارد: `A_Code` (و `IncField` که IDENTITY است).
- بقیه ستون‌های NOT NULL پیش‌فرض دارند (`((0))`، `((1))`، `((30))`، `((12))`، `('')`)، پس اگر در INSERT نیایند، SQL Server مقدار پیش‌فرض را می‌گذارد. ولی برنامه هلو صریحاً بعضی‌ها را ۰ می‌گذارد: `SerialUsage`، `TypePay`، `PricePay`، `HazArtSelect`، `Include_HazHaml`، `KartonSelPrice`، `A_Min`، `A_Max`، `Exist`، `Exist2`، `scot`، `Levy`، `FewTakhfif`، `DarsadTakhfif`، `Choice`، `WeightUnit`، و... (فهرست بخش ۷). برای سازگاری کامل با برنامه هلو، همین الگو را تکرار کنید.
- ستون‌های «تاریخ» در هلو از نوع `datetime` میلادی‌اند: `Finish_Date`، `Creation_Date`، `Endeditdate`، `FromModatDate`، `ToModatDate`، `EXPDate`. تاریخ شمسی فرم (مثل 1405/11/09) باید به میلادی تبدیل و ذخیره شود (مثلاً 2027-01-29).
- قیمت‌ها و مقادیر عددی کالا از نوع `float` هستند (`Sel_Price`، `Buy_Price`، `FixedBuy_Price`، `EndBuy_Price`، `MinPrice`، `MaxPrice`، `Exist`، `A_Min`، `A_Max`، `Levy`، `scot`، `DarsadForush`، `Karton`، `KartonSelPrice`، `PricePay` و...). `float` در SQL دقیق است ولی برای پول رایج (ریال) بهتر است عدد صحیح ذخیره شود.
- `A_Name` و `A_Country` و `Model` و `Place` و `Karton_Code` از نوع `varchar` (غیر Unicode) هستند. برای متن فارسی یا باید پیشوند `N` و ستون nvarchar باشد یا درج باید با کدپیج درست انجام شود؛ در برنامه هلو، متن فارسی در فیلدهای varchar ممکن است به `?` تبدیل شود. `Other1..Other6` و `Attribute` و `A_codeIdTax` و `PicturePath` از نوع `nvarchar` هستند؛ `Other7..Other10` از نوع `varchar(4000)`.
- `Include_Tax` در طراحی جدول پیش‌فرض ۰ دارد ولی برنامه هنگام ساخت کالای جدید مقدار ۱ گذاشت. `IsActive` پیش‌فرض ۱ دارد.
- `A_Code` چگونه ساخته می‌شود؟ در آزمایش: آخرین کد 0101003 بود و کالای جدید `A_Code=0101004` گرفت (و `A_Code_C` همان کدی شد که کاربر تایپ کرد: 0101099). `IncField` هم از ۴ به ۵ رفت. یعنی برنامه `A_Code` را از ترتیب کدها (یا از `IncField`) می‌سازد و کد کاربر جدا در `A_Code_C` ذخیره می‌شود. **قاعده دقیق تولید `A_Code` (مثلاً MAX+1 روی کدهای ۷ رقمی با صفر ابتدایی) تست نشد**؛ در برنامه خودتان باید قطعی و بدون تکرار باشد (مثلاً در یک تراکنش، MAX بگیرید و +۱ کنید، یا از `RIGHT('0000000'+CAST(IncField AS varchar),7)` بعد از INSERT استفاده کنید). `A_Code` طول ثابت ۷ کاراکتر دارد (`0101003`).

### 14-3) ستون‌های جدول‌های همراه (طبق دیتابیس)

**`ArticlePrice`** (تاریخچه قیمت) — برنامه هلو با هر ذخیره کالا یک ردیف می‌سازد:
| ستون | نوع | NULL؟ | پیش‌فرض | توضیح |
|---|---|---|---|---|
| `ID` | int | خیر | IDENTITY | خودکار |
| `A_Code` | varchar(7) | خیر | — | کد داخلی کالا |
| `SelID` | int | خیر | — | در تست ۱ |
| `Sel_Price` | float | خیر | `((0))` | قیمت فروش |
| `PoshakID` | int | خیر | `((0))` | ۰ |
| `ModifyDate` | datetime | بله | — | زمان تغییر |
| `Min_Price` | float | بله | — | حداقل فروش |
| `Max_Price` | float | بله | — | حداکثر فروش |
| `TakhfifRialy` | float | خیر | `((0))` | ۰ |
| `DarsadTakhfif` | float | خیر | `((0))` | ۰ |
| `Buy_ID` | int | خیر | `((0))` | ۰ |

**`HLOPictures`** (تصاویر کالا):
| ستون | نوع | NULL؟ | پیش‌فرض | توضیح |
|---|---|---|---|---|
| `ID` | int | خیر | IDENTITY | خودکار |
| `Code` | varchar(20) | خیر | — | `A_Code` کالا (نه `A_Code_C`) |
| `Picture` | image | خیر | — | بایت تصویر |
| `Type` | int | خیر | — | در تست ۱ |
| `PicturePath` | nvarchar(500) | بله | — | مسیر فایل اصلی |
| `image_src` | varchar(1) | خیر | `('H')` | 'H' |

**`COMMENT`** (مشخصات فني اضافه‌شده با «+ مشخصات فني»):
| ستون | نوع | NULL؟ | پیش‌فرض | توضیح |
|---|---|---|---|---|
| `M_Code` | int | خیر | IDENTITY | خودکار؛ در تست ۱ بود |
| `Comment` | nvarchar(4000) | بله | — | متن مشخصات |
| `Fac_Code` | varchar(20) | بله | — | NULL |
| `Fac_Type` | varchar(1) | خیر | `('')` | '' |
| `TypeComment` | int | خیر | `((0))` | در تست ۳ |
| `UserCodeInc` | int | خیر | `((-1))` | -1 |
| `CanEditCommentKartabl` | bit | خیر | `((1))` | 1 |
| `Sanad_code` | int | بله | — | NULL |

**`MSETUP2`** (تنظیمات؛ عنوان‌های مشخصات فني): ردیف‌های `Name` = `ArtLableOther1` تا `ArtLableOther10`، مقدار در ستون `String`. سراسری است.

**`UNIT`** (واحدها): `VahedCode` در `ARTICLE` به ردیف این جدول اشاره می‌کند (در تست: ۱ = «عدد»). ساختار کامل این جدول استخراج نشد.

### 14-4) ترتیب پیشنهادی برای «ثبت کالا» در برنامه شما (تراکنشی)
1. اعتبارسنجی ورودی: `A_Name` و `A_Code_C` (غیرخالی، `A_Code_C` تکراری نباشد).
2. `BEGIN TRAN`؛ ساخت `A_Code` یکتا (۷ رقمی).
3. `INSERT INTO ARTICLE (A_Code, A_Code_C, A_Name, ...)` فقط با ستون‌هایی که کاربر پر کرده؛ برای فیلدهای خالی، برنامه هلو آن‌ها را ۰ می‌گذارد (بخش ۷) — بهتر است همان‌ها صریحاً ۰ گذاشته شوند؛ برای ستون‌های «NULLمانده در رکورد جدید» (بخش ۷) اصلاً وارد نشوند تا NULL بماند.
4. `Creation_Date = GETDATE()` و `Endeditdate = GETDATE()`.
5. `INSERT INTO ArticlePrice (A_Code, SelID, Sel_Price, PoshakID, ModifyDate, Min_Price, Max_Price, TakhfifRialy, DarsadTakhfif, Buy_ID) VALUES (@A_Code, 1, @Sel_Price, 0, GETDATE(), @MinPrice, @MaxPrice, 0, 0, 0)`.
6. اگر تصویر هست: `INSERT INTO HLOPictures (Code, Picture, Type, PicturePath, image_src) VALUES (@A_Code, @img, 1, @path, 'H')`.
7. `COMMIT`.
8. برای حذف: `DELETE FROM HLOPictures WHERE Code=@A_Code`، `DELETE FROM ArticlePrice WHERE A_Code=@A_Code`، `DELETE FROM ARTICLE WHERE A_Code=@A_Code` (توجه: ردیف‌های `COMMENT` مربوط به مشخصات فني باقی می‌مانند).
9. اگر برنامه هلو هم‌زمان با این دیتابیس کار می‌کند، بعد از ثبت مستقیم در دیتابیس، کاربر باید پنجره کالا در هلو را ببندد و دوباره باز کند تا رکورد جدید را ببیند.

### 14-5) ساختار کامل ۱۵۶ ستون جدول `ARTICLE`
| # | ستون | نوع | طول | NULL؟ | پیش‌فرض |
|---|---|---|---|---|---|
| 1 | `A_Code` | varchar | 7 | خیر | — |
| 2 | `A_Code_C` | varchar | 50 | بله | `('')` |
| 3 | `A_Name` | varchar | 255 | بله | `('')` |
| 4 | `A_Country` | varchar | 50 | بله | `('')` |
| 5 | `Attribute` | nvarchar | 4000 | بله | `('')` |
| 6 | `PicturePath` | nvarchar | 500 | بله | `('')` |
| 7 | `Model` | varchar | 50 | بله | `('')` |
| 8 | `Buy_Price` | float | - | بله | — |
| 9 | `FirstBuy_Price` | float | - | بله | — |
| 10 | `EndBuy_Price` | float | - | بله | — |
| 11 | `Sel_Price` | float | - | بله | — |
| 12 | `Sel_Price2` | float | - | بله | — |
| 13 | `Sel_Price3` | float | - | بله | — |
| 14 | `Sel_Price4` | float | - | بله | — |
| 15 | `Sel_Price5` | float | - | بله | — |
| 16 | `Sel_Price6` | float | - | بله | — |
| 17 | `Sel_Price7` | float | - | بله | — |
| 18 | `Sel_Price8` | float | - | بله | — |
| 19 | `Sel_Price9` | float | - | بله | — |
| 20 | `Sel_Price10` | float | - | بله | — |
| 21 | `DarsadForush` | float | - | بله | — |
| 22 | `Tool_Arz` | bit | - | بله | — |
| 23 | `Moddat` | float | - | بله | — |
| 24 | `Weight2` | float | - | بله | — |
| 25 | `IncField` | int | - | خیر | IDENTITY (خودکار) |
| 26 | `Exist` | float | - | بله | — |
| 27 | `Exist2` | float | - | بله | — |
| 28 | `Finish_Date` | datetime | - | بله | — |
| 29 | `Place` | varchar | 50 | بله | `('')` |
| 30 | `A_Min` | float | - | بله | — |
| 31 | `A_Max` | float | - | بله | — |
| 32 | `First_exist` | float | - | بله | — |
| 33 | `First_exist2` | float | - | بله | — |
| 34 | `Exist_Mandeh` | float | - | بله | — |
| 35 | `Buy_Dollar` | float | - | بله | — |
| 36 | `Sel_Dollar` | float | - | بله | — |
| 37 | `Delete` | bit | - | بله | — |
| 38 | `Type_Anbar_C` | smallint | - | بله | — |
| 39 | `FewTakhfif` | float | - | بله | — |
| 40 | `DarsadTakhfif` | float | - | بله | — |
| 41 | `VahedCode` | int | - | بله | — |
| 42 | `HlpFieldL` | bit | - | بله | — |
| 43 | `Karton` | float | - | بله | — |
| 44 | `Basteh` | float | - | بله | — |
| 45 | `MyBuy_Price` | float | - | بله | — |
| 46 | `MaxPrice` | float | - | بله | — |
| 47 | `MinPrice` | float | - | بله | — |
| 48 | `DarsadPorsant` | float | - | بله | — |
| 49 | `weight` | float | - | بله | — |
| 50 | `Hajm` | float | - | بله | — |
| 51 | `User_Price` | float | - | بله | — |
| 52 | `Other6` | nvarchar | 4000 | بله | — |
| 53 | `Other5` | nvarchar | 4000 | بله | — |
| 54 | `Other4` | nvarchar | 4000 | بله | — |
| 55 | `Other3` | nvarchar | 4000 | بله | — |
| 56 | `Other2` | nvarchar | 4000 | بله | — |
| 57 | `Other1` | nvarchar | 4000 | بله | — |
| 58 | `SelectOrNo` | bit | - | بله | — |
| 59 | `State` | bit | - | بله | — |
| 60 | `ToolArzType` | varchar | 1 | بله | — |
| 61 | `SerialUsage` | bit | - | بله | — |
| 62 | `Include_Tax` | bit | - | خیر | `((0))` |
| 63 | `Levy` | float | - | بله | — |
| 64 | `scot` | float | - | بله | — |
| 65 | `Res_ArtTypeId` | varchar | 50 | بله | — |
| 66 | `ANegative_Sel` | bit | - | بله | — |
| 67 | `Creation_Date` | datetime | - | بله | — |
| 68 | `Endeditdate` | datetime | - | بله | — |
| 69 | `PLUNo` | int | - | خیر | `((0))` |
| 70 | `ReqRadifForAhan` | bit | - | خیر | `((1))` |
| 71 | `Check_Resting` | bit | - | خیر | `((0))` |
| 72 | `DarsadForush2` | float | - | بله | — |
| 73 | `DarsadForush3` | float | - | بله | — |
| 74 | `DarsadForush4` | float | - | بله | — |
| 75 | `DarsadForush5` | float | - | بله | — |
| 76 | `DarsadForush6` | float | - | بله | — |
| 77 | `DarsadForush7` | float | - | بله | — |
| 78 | `DarsadForush8` | float | - | بله | — |
| 79 | `DarsadForush9` | float | - | بله | — |
| 80 | `DarsadForush10` | float | - | بله | — |
| 81 | `Include_HazHaml` | bit | - | خیر | `((0))` |
| 82 | `TypePay` | smallint | - | خیر | `((0))` |
| 83 | `PricePay` | float | - | خیر | `((0))` |
| 84 | `HazArtSelect` | smallint | - | خیر | `((0))` |
| 85 | `Diamond` | varchar | 50 | بله | — |
| 86 | `DiamondPrice` | varchar | 30 | بله | — |
| 87 | `Emerald` | varchar | 50 | بله | — |
| 88 | `emeraldPrice` | varchar | 30 | بله | — |
| 89 | `Platinum` | varchar | 50 | بله | — |
| 90 | `PlatinumPrice` | float | - | بله | — |
| 91 | `Ruby` | varchar | 50 | بله | — |
| 92 | `RubyPrice` | varchar | 30 | بله | — |
| 93 | `Saphire` | varchar | 50 | بله | — |
| 94 | `SaphirePrice` | varchar | 30 | بله | — |
| 95 | `Silver` | varchar | 50 | بله | — |
| 96 | `SilverPrice` | float | - | بله | — |
| 97 | `Pearl` | varchar | 50 | بله | — |
| 98 | `PearlPrice` | varchar | 30 | بله | — |
| 99 | `Turqouise` | varchar | 50 | بله | — |
| 100 | `TurqouisePrice` | varchar | 30 | بله | — |
| 101 | `Other` | varchar | 50 | بله | — |
| 102 | `OtherPrice` | varchar | 30 | بله | — |
| 103 | `TolidNum` | varchar | 15 | بله | — |
| 104 | `Picture` | varchar | 255 | بله | — |
| 105 | `Gold` | varchar | 50 | بله | — |
| 106 | `GoldPrice` | float | - | بله | — |
| 107 | `j_Code` | varchar | 5 | بله | — |
| 108 | `j_Ojrat` | float | - | بله | — |
| 109 | `M_Code` | varchar | 5 | بله | — |
| 110 | `M_Ojrat` | float | - | بله | — |
| 111 | `Mekhrajkar` | bit | - | خیر | `((0))` |
| 112 | `Javahersaz` | bit | - | خیر | `((0))` |
| 113 | `Comment2` | varchar | 150 | بله | — |
| 114 | `Abkari_Ojrat` | float | - | خیر | `((0))` |
| 115 | `Sakht_Ojrat` | float | - | خیر | `((0))` |
| 116 | `IsAbkari` | bit | - | خیر | `((0))` |
| 117 | `IsSakht` | bit | - | خیر | `((0))` |
| 118 | `PriceTakhfif` | float | - | خیر | `((0))` |
| 119 | `FromModatDate` | datetime | - | بله | — |
| 120 | `ToModatDate` | datetime | - | بله | — |
| 121 | `UseInPortable` | bit | - | بله | `((1))` |
| 122 | `WeightUnit` | smallint | - | خیر | `((0))` |
| 123 | `Choice` | bit | - | خیر | `((0))` |
| 124 | `TimeService` | int | - | خیر | `((30))` |
| 125 | `TypeArt` | int | - | خیر | `((12))` |
| 126 | `ParchehClcType` | smallint | - | خیر | `((0))` |
| 127 | `EXPDate` | datetime | - | بله | — |
| 128 | `Other7` | varchar | 4000 | بله | — |
| 129 | `Other8` | varchar | 4000 | بله | — |
| 130 | `Other9` | varchar | 4000 | بله | — |
| 131 | `Other10` | varchar | 4000 | بله | — |
| 132 | `Karton_Code` | varchar | 50 | بله | — |
| 133 | `WebId` | int | - | خیر | `((0))` |
| 134 | `Synced` | bit | - | خیر | `((0))` |
| 135 | `SendToSite` | smallint | - | خیر | `((0))` |
| 136 | `Forosh_Ojrat` | float | - | خیر | `((0))` |
| 137 | `IsActive` | bit | - | خیر | `((1))` |
| 138 | `KartonSelPrice` | float | - | خیر | `((0))` |
| 139 | `CheckSize` | bit | - | خیر | `((0))` |
| 140 | `A_MinReq` | float | - | خیر | `((0))` |
| 141 | `A_MaxReq` | float | - | خیر | `((0))` |
| 142 | `Sigar_Levy` | float | - | خیر | `((0))` |
| 143 | `Sigar_Scot` | float | - | خیر | `((0))` |
| 144 | `First_Weight` | float | - | خیر | `((0))` |
| 145 | `ArtForKiosk` | bit | - | خیر | `((1))` |
| 146 | `FilterGroupId` | nvarchar | 3000 | خیر | `('')` |
| 147 | `ComputerName` | nvarchar | 50 | بله | — |
| 148 | `A_codeIdTax` | nvarchar | 50 | بله | — |
| 149 | `arz` | nvarchar | 50 | بله | — |
| 150 | `EshantionCount` | float | - | خیر | `((0))` |
| 151 | `FixedBuy_Price` | float | - | خیر | `((0))` |
| 152 | `Tool` | float | - | خیر | `((0))` |
| 153 | `Ghotr` | float | - | خیر | `((0))` |
| 154 | `FirstWeight` | float | - | بله | — |
| 155 | `LastWeight` | float | - | بله | — |
| 156 | `ArtScaleNo` | varchar | 50 | بله | — |

نکته: «طول» برای ستون‌های عددی و تاریخ «-» است. «پیش‌فرض» عین عبارت دیتابیس است؛ «—» یعنی پیش‌فرض ندارد.

### 14-6) چک‌لیست کوتاه برای هوش مصنوعی برنامه‌نویس
- این سند فقط بخش «کالا» را پوشش می‌دهد؛ بقیه بخش‌ها (فاکتور، طرف حساب و...) در آن نیست.
- نام دیتابیس `Holoo1`، جدول اصلی `ARTICLE`، کلید `A_Code` (varchar 7).
- ستون‌های ۰شونده و NULLشونده بخش ۷ را رعایت کن؛ ۰ را NULL نگذار.
- «کد کالا»ی کاربر = `A_Code_C`؛ `A_Code` خودکار و یکتا.
- تاریخ‌ها میلادی؛ مبلغ‌ها float (یا اگر پول ریالی است، decimal در برنامه خودت و تبدیل هنگام نوشتن).
- با هر ثبت کالا ردیف `ArticlePrice` هم بساز.
- تصاویر در `HLOPictures` با `Code = A_Code`.
- بخش‌های «تست نشد» (بخش ۱۲) را قطعی فرض نکن: `Exist2` (موجودي کارتن)، `TypePay`، `Res_ArtTypeId`، `COMMENT.M_Code`، قاعده تولید `A_Code`.
