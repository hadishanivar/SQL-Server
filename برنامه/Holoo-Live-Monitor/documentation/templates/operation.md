# ${operation_name}

> عملیات ضبط‌شده از نرم‌افزار هلو — تولیدشده توسط **Holoo Live SQL Monitor**.

## 1. Operation Description

${display_name}

- زمان شروع ضبط: `${started_at}`
- زمان پایان ضبط: `${ended_at}`
- رویدادهای شناسایی‌شده: ${event_count} (${related_count} مرتبط، ${suspicious_count} مشکوک)
- جدول‌های تغییرکرده: ${tables_count}

## 2. Database Changes

${tables_section}

### Changed Columns — آخرین مقدار قبل و بعد هر فیلد

${values_section}

> اگر همان فیلد و رکورد دوباره تغییر کند، فقط آخرین مقدار در این بخش می‌ماند؛ رویدادهای خام ضبط‌شده حذف نمی‌شوند.

> در صورت فعال بودن پوشانش (`mask`)، اطلاعات حساس مثل شماره تماس و
> مشخصات اشخاص مخفی شده‌اند؛ نسخهٔ خام فقط در `storage/` نگهداری می‌شود.

## 3. Relationships

- جدول‌های فهرست‌شده از روی رویدادهای واقعی استخراج شده‌اند.
- کلیدهای اصلی/خارجی: در `database-full-documentation.md` قابل پیگیری است.

## 4. Execution Sequence

ترتیب واقعی تغییرات (بر اساس زمان شناسایی):

${sequence_section}

### رویدادهای مشکوک (نسبت داده‌نشده)

${suspicious_section}

## 5. Business Logic

شواهد جمع‌آوری‌شده:

${evidence_section}

پرسش‌های باقی‌مانده برای تأیید:

${questions_section}

نوع استنباطی عملیات: `${kind}` — ${kind_confidence}

## 6. Developer Notes

- فقط رفتار تأییدشدهٔ دیتابیس به‌عنوان رفتار قطعی مستند می‌شود.
- اطلاعات استنباطی و بررسی‌نشده با برچسب اطمینان مشخص شده‌اند.
- این سند پس از تأیید شما با وضعیت `verified` ذخیره می‌شود.

### نمونه SQL مرتبط

${sql_sample}

## 7. Confidence

${confidence}

وضعیت سند: ${status}
