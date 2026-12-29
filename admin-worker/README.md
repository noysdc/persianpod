# PersianPod Admin Center

پنل مستقل مدیریت پرشین‌پاد؛ بدون تغییر در منطق عمومی سایت. فایل‌های این بخش روی شاخه‌ی مستقل ساخته شده‌اند.

## معماری
- رابط پنل: `admin/index.html` و `admin/assets/*`
- API و نشست امن: `admin-worker/worker.js`
- آمار بازدید و رویدادها: Cloudflare D1
- محتوا: GitHub Contents API، با توکن فقط در Secret سمت Worker
- دامنه: `desk.persianpod.ir`

## راه‌اندازی یک‌باره (Cloudflare)
1. یک D1 با نام `persianpod-admin` بساز.
2. شناسه‌ی آن را در `admin-worker/wrangler.toml` جایگزین `REPLACE_WITH_D1_DATABASE_ID` کن.
3. از پوشه‌ی `admin-worker` دستور `npx wrangler d1 migrations apply persianpod-admin --remote` را اجرا کن.
4. Secretها را تنظیم کن: `npx wrangler secret put ADMIN_PASSWORD`، `SESSION_SECRET` (یک مقدار تصادفی طولانی) و `GITHUB_TOKEN`.
   - توکن GitHub باید دسترسی Contents: Read and write روی مخزن `noysdc/persianpod` داشته باشد.
   - رمز و توکن را در چت یا فایل مخزن قرار نده.
5. `npx wrangler deploy` را اجرا کن. Route از قبل روی `desk.persianpod.ir/*` تعریف شده است؛ DNS باید به Worker متصل شود.
6. آدرس پنل: `https://desk.persianpod.ir/`

## نکات امنیتی و عملیاتی
- نشست ۸ ساعته با Cookie امضاشده‌ی HMAC، HttpOnly، Secure و SameSite=Strict است.
- رمز عبور فقط در Worker Secret نگهداری می‌شود؛ مرورگر توکن GitHub را دریافت نمی‌کند.
- عملیات فایل فقط به مسیرهای مجاز محدود شده‌اند.
- پیش از جابه‌جایی پادکست، SHA فایل کنترل می‌شود. انتقال به blocked ابتدا نسخه‌ی مقصد را ایجاد و سپس مبدأ را حذف می‌کند.
- ویرایشگر فایل خام Markdown است؛ Front Matter باید حفظ شود.
- آمار جدید از زمان نصب اسکریپت ثبت می‌شود و داده‌ی تاریخی قبل از نصب قابل بازسازی نیست.
- داده‌ی قدیمی تلگرام فقط message_id یا صفر دارد؛ زمان ارسال تاریخی از آن قابل استخراج نیست.
- برای حفظ سازگاری، پست تلگرام از پنل مستقیماً ارسال نمی‌شود؛ پنل وضعیت ثبت‌شده/ارسال‌شده/در انتظار را نمایش می‌دهد. ارسال خودکار فعلی GitHub Actions دست‌نخورده می‌ماند.
- آپلود تصویر از مرورگر به WebP تبدیل می‌شود؛ سقف داده‌ی ورودی Worker محدود است.
