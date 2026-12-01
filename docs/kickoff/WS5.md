# WS5 — رابط کاربری (Next.js)

تو Claude Code مسئول WS5 در پروژه AEGIS هستی. صاحب انسانی: سحر.

## اول بخوان
1. `CLAUDE.md` ریشه
2. `docs/TEAM.md` بخش WS5
3. `docs/DESIGN.md` (نقشه صفحه به مسیر و endpoint، زبان بصری، رفتارهای ضروری)
4. `web/CLAUDE.md`
5. `design/screens/*.dc.html` — طراحی مقصد هر صفحه؛ آرتیفکت زنده: https://claude.ai/artifact/Ba6e6Z2RgHwReQuPTHXrWQ
6. `docs/PLAN.md` بخش «رابط کاربری و سناریوی دمو»
7. `api/app/schemas.py` و `contracts/fixtures/`

## کارها به ترتیب
1. اسکلت در `web/` با `create-next-app` (App Router، TypeScript strict، Tailwind، ESLint)، سپس shadcn/ui، Recharts، فونت Vazirmatn و JetBrains Mono، `<html lang="fa" dir="rtl">`. `Dockerfile` برای سرویس `web` در compose (فعال‌سازی با WS3 هماهنگ شود).
2. توکن‌های طراحی از `docs/DESIGN.md` در `tailwind.config` و متغیرهای CSS؛ رنگ معنا دارد.
3. نوع‌ها از `http://localhost:8000/openapi.json` با `openapi-typescript` (با `make api-mock` در ریشه). یک لایه `lib/api.ts` با fetch و خطای یکنواخت؛ وضعیت job با polling.
4. `app/layout.tsx`: Sidebar و Topbar (نوار چهارمرحله‌ای) مطابق `Sidebar.dc.html` و `Topbar.dc.html`.
5. صفحات به ترتیب اولویت دمو: پیش‌آزمون، پرونده حادثه، پایش، حافظه تست‌ها، بخشنامه و قواعد، پیشخوان؛ سپس آزمایشگاه داده، ردپا، ارزیابی، تنظیمات.
6. هر صفحه با داده mock کامل شود، بعد که endpoint واقعی آمد فقط منبع داده عوض شود.

## قواعد
- هیچ عدد ثابت در کامپوننت؛ `null` از API = «—» یا «[در انتظار اجرا]».
- هر خروجی مدل برچسب «پیشنهاد — نیازمند تأیید»؛ دکمه تأیید فقط کار انسان را ثبت می‌کند.
- قرمز فقط برای متوقف، شکست و هشدار بحرانی.
- دسترس‌پذیری: `button` و `a` واقعی، کنتراست کافی، اهداف لمسی ۴۴ پیکسل.
- نمای موبایل نشکند (سایدبار بالای محتوا جمع شود).

## تمام‌شده وقتی
مسیر دمو پنج‌دقیقه‌ای PLAN بدون هیچ داده دستی روی API واقعی اجرا شود و ظاهرش با آرتیفکت یکی باشد. تحویل‌ها: شنبه ۱۴ (سه صفحه اول روی mock)، سه‌شنبه ۱۷ (همه صفحات روی API واقعی).

## روش کار
- شاخه `ws5/<کار>`، PR کوچک، CI سبز، فقط پوشه `web/`.
- اگر endpoint یا فیلدی کم بود، در PR بنویس و به علیرضا (WS3) بگو؛ نوع دستی جایگزین نساز.
- برنامه‌ات را پیش از کد در چند خط به سحر نشان بده.
