# web — رابط کاربری AEGIS (WS5)

Next.js 15 (App Router) · TypeScript strict · Tailwind v4 · Recharts · Vazirmatn و JetBrains Mono (محلی، از `@fontsource`، بدون Google Fonts) · `<html lang="fa" dir="rtl">`.

## اجرا در توسعه

```bash
make api-mock          # در ریشه: API با fixtureها روی :8000
cd web && npm install && npm run dev   # http://localhost:3000
```

`/api/*` در توسعه با rewrite در `next.config.ts` به `API_ORIGIN` (پیش‌فرض `http://localhost:8000`) می‌رود؛ در تولید Caddy همین مسیر را به سرویس `api` می‌دهد و `X-API-Key` را اضافه می‌کند، پس کلید هیچ‌وقت به مرورگر نمی‌رسد.

## نوع‌ها (دستی ننویس)

- `npm run types:fetch` — از `http://localhost:8000/openapi.json`
- `npm run types:code` — مستقیم از کد `api/` بدون سرور (روتر WS2 را هم می‌گیرد تا وقتی `main.py` آن را mount کند)
- خروجی: `openapi.json` و `lib/api-types.ts`؛ استفاده با `Schema<"Alert">` از `lib/api.ts`.

## ساختار

- `app/layout.tsx` — Sidebar و Topbar (نوار چهارمرحله‌ای)؛ هر صفحه یک پوشه زیر `app/`
- `lib/api.ts` — تنها لایه fetch، خطای یکنواخت `ApiError`، `pollJob` برای jobها
- `lib/format.ts` — عدد فارسی، ریال/تومان، basis point؛ `null` → «—»
- `lib/nav.ts` — نقشه صفحه به مسیر (مطابق `docs/DESIGN.md`)
- `app/globals.css` — توکن‌های طراحی (Tailwind v4 به‌جای `tailwind.config` از `@theme` استفاده می‌کند)
- `components/ui/` — Card، Badge، ProposalBadge («پیشنهاد — نیازمند تأیید»)

## صفحه‌ها و منبع داده

| مسیر | داده | وضعیت |
| --- | --- | --- |
| `/` پیشخوان | `/alerts`، `/audit`، `/jobs` | خط عرضه و نمودار ۳۰ روزه منتظر endpoint |
| `/circulars`، `/circulars/[id]?ruleset=` | `POST /documents`، `/documents/{id}/extract`، `/extractions/{id}` یا `/rulesets/{id}` | تأیید قاعده‌نامه منتظر `POST /rulesets/{id}/approve` |
| `/rehearsal?report=` | `POST /rehearsals` → job → `/rehearsals/{id}/report` | نمودار مرزی و ماتریس پوشش منتظر فیلد در گزارش |
| `/monitor?dataset=` | `POST /replay`، `/alerts`، `/complaint-clusters` | نمودار زمانی و کنترل سرعت منتظر endpoint |
| `/incidents`، `/incidents/[id]` | `/alerts/{id}/investigate`، `/incidents/{id}`، `/incidents/{id}/confirm` | — |
| `/memory?incident=` | `/incidents/{id}/propose-test`، `/proposed-test`، `/tests/{id}/approve` | فهرست کل حافظه منتظر endpoint |
| `/lab` | `POST /faults`، `/faults/{id}/result` | فقط با `AEGIS_DEMO=1` |
| `/traces?object=` | `/audit`، `/audit/verify`، `/jobs` | — |
| `/evaluation` | تعریف شاخص‌ها از PLAN | عدد فقط از `make bench` |
| `/settings` | `/health` | فقط‌خواندنی |

هرجا API داده‌ای نمی‌دهد، کارت «[در انتظار اجرا]» با علتش نمایش داده می‌شود؛ هیچ عدد نمونه‌ای در کد نیست.

## بررسی

```bash
npm run check   # typecheck + lint + build
```

## تست e2e و دسترس‌پذیری (لو-۹، لو-۱۰)

```
cd web && npm ci
npm run test:e2e        # Playwright: مسیر دمو + axe روی ۱۳ صفحه + صفحه‌کلید
```

- خودش `make api-mock` (روی :8010، بدون کلید و دیتابیس) و build تولیدی رابط (روی :3010) را بالا می‌آورد؛ استک محلی :8000/:3000 دست نمی‌خورد. پیش‌نیاز: `make setup` برای پایتون.
- برای اجرای سریع روی `next dev` در حال اجرا: `E2E_API_PORT=8000 E2E_WEB_PORT=3000 npm run test:e2e`.
- `e2e/demo-path.spec.ts`: پیشخوان → بخشنامه و قواعد → گزارش پیش‌آزمون → پایش → پرونده (فرضیه، شاهد، ردپا) → حافظه تست، و گشتن همه منوها؛ هر خطای اجرای JS در صفحه تست را رد می‌کند. کارهای نوشتنی (POST) با API واقعی بررسی می‌شوند، نه اینجا.
- `e2e/a11y.spec.ts`: axe-core با برچسب‌های WCAG 2.1 A/AA (کنتراست، نام دسترس‌پذیر، نقش‌ها، ناحیه اسکرول قابل فوکوس) روی همه صفحه‌ها؛ اولین Tab لینک «پرش به محتوای اصلی» است؛ حلقه فوکوس روی هر کنترل دیده می‌شود؛ هیچ `aria-label` انگلیسی نیست.
- کنتراست: `--muted-2` از `#7A8898` طرح به `#626E7B` تیره شد تا روی همه سطح‌ها (سفید، `--bg` و رنگ‌های کم‌رنگ) دست‌کم ۴٫۵:۱ باشد.
- جعبه‌های اسکرول افقی (جدول‌ها، کد) با `scrollRegion()` از `lib/a11y.ts` نام فارسی و `tabIndex` می‌گیرند.

## اسکرین‌شات دک و ویدیو (لو-۶)

پنج صفحه دمو با وضوح ۲x، از سرور (پس از `make demo`):

```bash
BASE=https://<دامنه> DEMO_USER=demo DEMO_PASS='…' NODE_PATH=$(npm root -g) node web/scripts/screens.cjs
```

اسکریپت مسیر دمو را مثل بیننده طی می‌کند (بخشنامه و قاعده‌نامه قفل‌شده ← پیش‌آزمون روی نسخه خطادار ← بازپخش `demo/F2` ← پرونده هشدار ← حافظه) و `design/assets/screens/01-circular.png` تا `05-memory.png` را می‌نویسد. هیچ چیزی جز انتخاب‌های ارائه‌دهنده وارد صفحه نمی‌شود. تحقیق ایجنت با مدل واقعی اجرا می‌شود، پس کلید آروان باید روی سرور باشد.

## حالت ارائه (لو-۷)

پیش از **هر** ضبط:

1. روی سرور: `make demo` (داده از نو، api و worker دوباره راه می‌افتند).
2. مرورگر تمیز بدون نوار ابزار، با حالت ارائه خود رابط (`?present=1`، پایین):
   - `web/scripts/present.sh chrome https://<دامنه>` (پنجره app، پروفایل موقت بی‌افزونه)
   - `web/scripts/present.sh firefox https://<دامنه>` (kiosk تمام‌صفحه)
3. یک بار Basic Auth را وارد کنید؛ سپس مسیر ویدیو (`docs/VIDEO_SCRIPT.md`) را یک دور بی‌ضبط طی کنید.
4. فهرست بررسی در هر دو مرورگر: بدون اسکرول افقی، اعداد فارسی، نوار چهارمرحله‌ای پیداست، کارت هشدار با نبض قرمز، هیچ کارت «خطا» یا «سرور API در دسترس نیست».

بررسی خودکار در جلسه Claude Code (Chromium headless، ۱۵۳۶×۸۶۴ CSS px = ۱۹۲۰×۱۰۸۰ با زوم ۱۲۵٪): هیچ صفحه‌ای اسکرول افقی ندارد و هیچ خطای صفحه‌ای نیست. Firefox و پنجره واقعی را انسان بررسی می‌کند.

### `?present=1` (لو-۱۱)

افزودن `?present=1` به هر نشانی (مثلاً `https://<دامنه>/?present=1`) حالت ارائه را برای همان زبانه روشن می‌کند و `?present=0` خاموش:

- زوم ۱۲۵٪ داخل صفحه (`zoom` در CSS؛ Chrome و Firefox ۱۲۶ به بعد)، پس مرورگر روی ۱۰۰٪ می‌ماند؛
- جزئیات فنی پنهان می‌شود (کلاس `tech-detail`): منبع endpoint/فیلد زیر کارت‌های عدد، مسیر API در کادر خطا، JSON خام ردپا، کادر جست‌وجو، مسیر فایل‌های گزارش ارزیابی، نام embedder. پیام خطا، برچسب «داده نمونه مصنوعی» و «پیشنهاد — نیازمند تأیید» هرگز پنهان نمی‌شوند؛
- روشن کردنش همیشه از صفحه اصلی شروع می‌کند و پارامتر را از نوار نشانی برمی‌دارد؛ وضعیت در `sessionStorage` می‌ماند تا لینک‌های داخلی آن را نگه دارند.

تست: `e2e/present.spec.ts`.

## بررسی وضعیت‌ها

- `scripts/ui-states/check.cjs` با `scripts/ui-states/fake_api.py`: هر صفحه وقتی API ۵۰۱، خالی، کند یا قطع است.
- `scripts/ui-states/digits.cjs`: رقم لاتین بیرون از شناسه و کد.
