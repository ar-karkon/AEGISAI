# web/ — رابط کاربری (WS5)

هدف: همان ظاهر و رفتار `design/screens/*.dc.html` (آرتیفکت: https://claude.ai/artifact/Ba6e6Z2RgHwReQuPTHXrWQ). نقشه صفحه به مسیر و endpoint: `docs/DESIGN.md`.

- Next.js 15 (App Router)، TypeScript strict، Tailwind، shadcn/ui، Recharts، فونت Vazirmatn، `<html lang="fa" dir="rtl">`.
- رنگ‌ها و قواعد بصری در `docs/DESIGN.md` → به `tailwind.config` و متغیرهای CSS منتقل شوند؛ رنگ معنا دارد، جای دیگر استفاده نشود.
- داده فقط از API (`NEXT_PUBLIC_API_BASE`، پیش‌فرض `/api/v1`). در توسعه: `make api-mock` روی :8000.
- نوع‌ها از `contracts/fixtures/*.json` یا `http://localhost:8000/openapi.json` (مثلاً openapi-typescript)؛ نوع دستی ننویس.
- هیچ عدد ثابت در کامپوننت‌ها. اگر API عددی را `null` داد، «—» یا «[در انتظار اجرا]» نشان بده.
- Sidebar و Topbar در `app/layout.tsx`. هر صفحه یک پوشه زیر `app/`.
- اسکلت را با `create-next-app` در همین پوشه بساز و `Dockerfile` اضافه کن تا سرویس `web` در compose فعال شود (هماهنگی با WS3).
