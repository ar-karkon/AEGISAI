# طراحی مقصد — نقشه صفحه‌ها برای WS5

آرتیفکت کلیک‌پذیر (منبع اصلی، همیشه به‌روزتر از این پوشه): https://claude.ai/artifact/Ba6e6Z2RgHwReQuPTHXrWQ

کپی محلی هر صفحه در `design/screens/*.dc.html` است: HTML خوانا با استایل inline و منطق در `renderVals()`. این فایل‌ها **مرجع ظاهر و رفتار** هستند، نه کد قابل استفاده مستقیم؛ در Next.js با کامپوننت‌های واقعی بازسازی می‌شوند. عددهای داخلشان داده نمونه است؛ عدد واقعی از API می‌آید.

## صفحه‌ها

| فایل طراحی | مسیر Next.js | endpointها (PLAN «API») | fixture برای mock |
| --- | --- | --- | --- |
| `Main.dc.html` پیشخوان | `/` | `GET /alerts`، `GET /rehearsals/{id}/report`، `GET /audit` | `alerts`, `rehearsal_report_buggy`, `audit` |
| `Circulars.dc.html` بخشنامه و قواعد | `/circulars/[id]` | `POST /documents`، `POST /documents/{id}/extract`، `GET/PATCH /rules/{id}`، `POST /rulesets/{id}/approve` | `document`, `ruleset` |
| `Rehearsal.dc.html` پیش‌آزمون | `/rehearsal` | `POST /rehearsals`، `GET /jobs/{id}`، `GET /rehearsals/{id}/report` | `rehearsal_report_buggy`, `rehearsal_report_fixed`, `jobs` |
| `Monitor.dc.html` پایش | `/monitor` | `POST /replay`، `GET /alerts`، `GET /complaint-clusters` | `alerts`, `complaint_clusters` |
| `Investigation.dc.html` پرونده حادثه | `/incidents/[id]` | `POST /alerts/{id}/investigate`، `GET /incidents/{id}`، `POST /incidents/{id}/confirm` | `incident` |
| `Memory.dc.html` حافظه تست‌ها | `/memory` | `POST /incidents/{id}/propose-test`، `POST /tests/{id}/approve` | `proposed_test` |
| `DataLab.dc.html` داده و تزریق خطا | `/lab` | `POST /faults`، `GET /faults/{id}/result` | `fault_result` |
| `Evaluation.dc.html` ارزیابی | `/evaluation` | `bench/out/results.csv` (فایل، نه API) | — |
| `Traces.dc.html` ردپا و لاگ | `/traces` | `GET /audit`، `GET /jobs`، `GET /health` | `audit`, `jobs`, `health` |
| `Settings.dc.html` تنظیمات | `/settings` | فقط‌خواندنی از `GET /health` در MVP | `health` |
| `Sidebar.dc.html`، `Topbar.dc.html` | `app/layout.tsx` | — | — |

همه مسیرها زیر `/api/v1`.

## زبان بصری

- تم روشن. زمینه `#F5F7FA`، کارت `#FFFFFF` با حاشیه `#E3E8EF` و گوشه ۱۸ تا ۲۰ پیکسل.
- متن `#0B1B2B`، متن کم‌رنگ `#5B6B7C` و `#7A8898`؛ سرمه‌ای برند `#0A2540` برای دکمه اصلی.
- **رنگ معنا دارد** (در همه صفحه‌ها یکسان):
  - فیروزه‌ای `#12C9A8` (متن `#065E4F`) = سالم، تأیید، عبور
  - قرمز `#E5484D` (متن `#C4262B`) = متوقف، شکست، هشدار بحرانی — **فقط همین‌ها**
  - کهربایی `#F5B83D` (متن `#8A5A00`) = هشدار متوسط، ابهام، نامعلوم
  - بنفش `#6E56CF` (متن `#5239B5`) = کار ایجنت و مدل («پیشنهاد — نیازمند تأیید»)
  - آبی `#1E73E8` (متن `#1E5BB8`) = اطلاعات، لینک، شناسه
- فونت: Vazirmatn برای متن، JetBrains Mono برای کد، شناسه و مسیر (با `direction: ltr`).
- اعداد فارسی با `Intl.NumberFormat('fa-IR')`؛ مبلغ‌ها با واحد (ریال یا تومان) کنارشان.
- انیمیشن کوتاه: ورود کارت (fade + ۱۰px بالا، ۰٫۵ ثانیه)، رسم خط نمودار، رشد میله، نبض قرمز روی هشدار باز. هیچ انیمیشن تزئینی دیگری.
- هر خروجی مدل برچسب بنفش «پیشنهاد — نیازمند تأیید» دارد؛ هر عدد کنار منبعش (شناسه شاهد یا بند).

دارایی‌ها: `design/assets/` (لوگوی سپر و wordmark با پس‌زمینه شفاف، بنرها و پوستر اصلی).

## رفتارهایی که باید عیناً بماند

- نوار چهارمرحله‌ای بالای صفحه (پیش‌آزمون ← پایش ← تحقیق ← یادگیری) همیشه پیداست و مرحله فعلی را نشان می‌دهد.
- «خط عرضه» در پیشخوان: هر کمپین یک ردیف، نقطه رنگی در ایستگاه فعلی، خط عمودی «لحظه عرضه».
- پیش‌آزمون: انتخاب نسخه، نوار پیشرفت job، حکم بزرگ «متوقف / آماده عرضه»، نمودار تست‌های مرزی، ماتریس پوشش، جدول شکست با مورد انتظار / واقعی / بند.
- پایش: بازپخش با سرعت قابل تغییر، سه شاخص هم‌ردیف با بازه مورد انتظار، کارت هشدار با اثر مالی و سیگنال‌های ادغام‌شده.
- پرونده: دو نما («پرونده و فرضیه‌ها» و «ردپای ایجنت»)، درخت فرضیه با شاهد، دکمه تأیید علت فقط برای انسان.
- حافظه: اعتبارسنجی سه‌نسخه‌ای تست جدید پیش از دکمه تأیید.
