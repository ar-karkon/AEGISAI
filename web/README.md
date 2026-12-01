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
