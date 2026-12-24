# مستندات کامل دیتابیس `${database_name}`

> تولیدشده توسط **Holoo Live SQL Monitor** — فقط اطلاعات واقعیِ خروجی بازرسی ثبت شده است.

## ۱. اطلاعات کلی

- نام دیتابیس: `${database_name}`
- سرور: `${server_name}`
- نسخه SQL Server: `${sql_version}`
- Edition: `${edition}`
- سطح سازگاری: `${compatibility_level}`
- زمان آخرین بررسی ساختار: `${checked_at}`
- تعداد جدول‌ها: ${tables_count}
- اطمینان: ${confidence_note}

## ۲. جدول‌ها و ستون‌ها

${tables_section}

## ۳. ارتباط جداول (کلیدهای خارجی)

${relationships_section}

## ۴. Viewها

${views_section}

## ۵. Stored Procedureها

${procedures_section}

## ۶. Triggerها

${triggers_section}

## ۷. شاخص‌ها

${indexes_section}

## ۸. محدودیت‌ها و Constraints

${constraints_section}

---

## اصول ثبت این سند

- فقط رفتار تأییدشدهٔ دیتابیس از خروجی واقعی بازرسی آمده است؛ دادهٔ حدسی در جدول‌ها نوشته نمی‌شود.
- این سند به‌صورت خودکار نسخه‌بندی می‌شود؛ نسخه‌های قبلی در پوشهٔ `archive/` نگهداری می‌شوند.
- با هر بازرسی جدید، مقدار «زمان آخرین بررسی» به‌روز می‌شود.
