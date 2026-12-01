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

## بررسی

```bash
npm run typecheck && npm run lint && npm run build
```
