# PersianPod Admin Center

پنل مستقل مدیریت پرشین‌پاد. کد پنل و Worker از منطق سایت عمومی جدا هستند؛ فقط داده‌ی منوی اصلی و اسکریپت آمار بازدید به سایت متصل شده‌اند.

## امکانات
- داشبورد شمارنده‌ها
- فهرست و ویرایش فایل‌های پادکست
- انتقال اتمیک پادکست به `_blocked` و بازگردانی
- ساخت و ویرایش مطالب `_learn` و صفحات مستقل Markdown
- آپلود و تبدیل تصویر به WebP
- وضعیت پست‌های تلگرام بر اساس `_data/tg_posts.json`
- آمار بازدید جدید در D1، بدون Google Analytics و بدون ذخیره IP
- ویرایش هفت آیتم منوی اصلی
- گزارش فعالیت مدیریتی

## راه‌اندازی Cloudflare و GitHub (یک‌بار)

### ۱. ساخت D1
در ترمینال، دستور زیر را اجرا کن:
```bash
npx wrangler d1 create persianpod-admin
```
شناسه‌ی `database_id` خروجی را بردار. نیازی به قرار دادن آن در فایل مخزن نیست.

### ۲. ساخت API Token در Cloudflare
یک API Token بساز که برای حساب و Zone پرشین‌پاد این دسترسی‌ها را داشته باشد:
- Account — Workers Scripts: Edit
- Account — D1: Edit
- Zone — Workers Routes: Edit
- Zone — Zone: Read

شناسه‌ی Account را هم از داشبورد Cloudflare بردار.

### ۳. افزودن GitHub Variables
در مخزن `noysdc/persianpod` برو به Settings → Secrets and variables → Actions → Variables و این دو مقدار را بساز:
- `CLOUDFLARE_ACCOUNT_ID` = شناسه‌ی حساب Cloudflare
- `CLOUDFLARE_D1_DATABASE_ID` = شناسه‌ی D1 مرحله‌ی اول

### ۴. افزودن GitHub Secrets
در همان بخش، تب Secrets را باز کن و این چهار Secret را بساز:
- `CLOUDFLARE_API_TOKEN` = توکن API مرحله‌ی دوم
- `PERSIANPOD_ADMIN_PASSWORD` = رمز قوی و منحصربه‌فرد ورود به پنل
- `PERSIANPOD_SESSION_SECRET` = یک رشته‌ی تصادفی طولانی (حداقل ۳۲ بایت)
- `PERSIANPOD_GITHUB_TOKEN` = توکن جداگانه با دسترسی Contents: Read and write و Actions: Read and write فقط روی مخزن `noysdc/persianpod` (دسترسی Actions برای صف و ارسال دستی تلگرام لازم است)

هیچ‌کدام از رمزها یا توکن‌ها را در فایل‌ها یا گفتگو قرار نده.

### ۵. DNS و Deploy
در Cloudflare DNS یک رکورد CNAME با نام `desk` به `persianpod.ir` بساز و Proxy آن را روشن کن (اگر از قبل وجود دارد، رکورد تکراری نساز).

سپس در GitHub برو به Actions → **Deploy PersianPod admin Worker** → Run workflow و گزینه‌ی Deploy را اجرا کن. این Workflow ابتدا Migrationهای D1 را اعمال می‌کند، Secretها را به Worker می‌فرستد و سپس Worker را Deploy می‌کند.

آدرس پنل:
`https://desk.persianpod.ir/`

برای بررسی سلامت سرویس:
`https://desk.persianpod.ir/api/health`

## امکانات افزوده‌ی مرکز عملیات
- بازیابی آرشیو HTML/JSON تلگرام به صندوق درخواست‌ها با تشخیص موارد تکراری.
- یادداشت داخلی درخواست‌ها و تاریخچه‌ی تغییرات/بازگردانی نسخه‌ی پادکست‌ها.
- پایش چرخشی RSS هر ۶ ساعت و صف انتشار تلگرام با بررسی دوره‌ای ۱۵ دقیقه‌ای.
- گزارش بازدید صفحات پادکست، ورود دومرحله‌ای TOTP، لغو نشست‌ها و پشتیبان‌گیری/بازیابی ادغامی D1.

## نکات امنیتی و عملیاتی
- ورود با حساب اصلی Worker یا حساب‌های جداگانه‌ی مدیر/ویرایشگر/فقط‌خواندنی؛ رمز حساب‌های جداگانه با PBKDF2 هش می‌شود.\n- نشست ۸ ساعته با Cookie امضاشده‌ی HMAC، HttpOnly، Secure و SameSite=Strict است و مدیر می‌تواند نشست‌های دیگر را لغو کند.
- رمز عبور و توکن GitHub فقط در Secretهای Worker نگهداری می‌شوند؛ مرورگر هرگز توکن GitHub را دریافت نمی‌کند.
- ورود ناموفق محدود شده و درخواست‌های مدیریتی به مبدأ پنل محدود هستند.
- انتقال پادکست بین پوشه‌ی اصلی و `_blocked` با یک Git commit اتمیک انجام می‌شود.
- ویرایشگر فایل خام Markdown است؛ Front Matter را حفظ کن.
- آمار از زمان فعال‌شدن Worker ثبت می‌شود و داده‌ی تاریخی قبل از نصب قابل بازیابی نیست. شناسه‌ی بازدیدکننده تصادفی در مرورگر ذخیره می‌شود؛ IP ذخیره نمی‌شود.
- داده‌ی قدیمی تلگرام فقط message_id یا صفر دارد؛ زمان ارسال تاریخی از آن قابل استخراج نیست.
- صف انتشار تلگرام از طریق همان Workflow موجود اجرا می‌شود؛ زمان‌بندی خودکار قبلی حفظ شده و ارسال مجدد فقط با تأیید صریح شناسه‌ی پادکست ممکن است. برای این قابلیت، توکن GitHub باید Actions: Read and write هم داشته باشد.
- تصاویر در مرورگر به WebP تبدیل می‌شوند و در مخزن ذخیره می‌شوند.
