# WS2 — وقتی درگاه و کلید آروان آماده شد

همه کد WS2 ساخته و با مدل جعلی تست شده است. این چند قدم آن را روی مدل واقعی می‌سنجد. هیچ عددی را دستی در اسلاید یا `DECISIONS.md` ننویس؛ فقط خروجی همین دستورها.

## ۱. تنظیم
در `.env` روی سرور (هرگز در ریپو):
```
ARVAN_BASE_URL=https://arvancloudai.ir/gateway/models/<gateway-id>/v1
ARVAN_API_KEY=<کلید>
MODEL_MAIN=qwen3-30b-a3b
MODEL_COMPARE=gpt-oss-120b
MODEL_EMBED=bge-m3
```
نام مدل‌ها باید دقیقاً همان باشد که پنل درگاه نشان می‌دهد.

## ۲. تست دودقیقه‌ای درگاه
```
cd api && python scripts/probe_arvan.py
```
چهار بررسی: (A) `response_format` با JSON Schema، (B) tool calling بومی، (C) قاعده فارسی، (D) embedding با BGE-M3.
- اگر A شکست خورد مشکلی نیست: `complete_json` خودش به پرامپت + اعتبارسنجی + یک بار اصلاح برمی‌گردد (C همین مسیر را می‌سنجد).
- B لازم نیست؛ ایجنت به tool calling بومی وابسته نیست.
- اگر در A یا C علامت `has<think>` دیدی، `LLM_NO_THINK=1` را در `.env` بگذار، دوباره اجرا کن و تأخیر و توکن را مقایسه کن.
- جدول خروجی را با تاریخ در یک ردیف `docs/DECISIONS.md` بنویس (ردیف «تست درگاه آروان … هنوز اجرا نشده» را جایگزین کن).

## ۳. ارزیابی ایجنت و حادثه به تست
```
make seed
cd api && python scripts/eval_agent.py                  # Qwen3
cd api && python scripts/eval_agent.py --role compare   # gpt-oss-120b برای مقایسه
```
خروجی در `api/scripts/out/eval_agent.md` و `.json`: رتبه علت درست برای F1 تا F5، فرضیه‌ها، ابزارها، ادعای بی‌شاهد حذف‌شده، توکن، هزینه ریالی، زمان، و اعتبار تست ساخته‌شده.
- تطبیق علت خودکار است؛ ستون فرضیه‌ها را یک نفر بازبینی کند.
- هدف F2 (معیار «تمام‌شده» WS2): علت درست در رتبه ۱ و تست معتبر.
- اگر رتبه ضعیف بود: گام‌های ایجنت در فایل json (`hypotheses`) و پرونده (`steps`) را ببین؛ پرامپت در `api/app/agent/orchestrator.py` (`SYSTEM_PROMPT`) است.

## ۴. روی استک کامل
پیش‌نیاز: router WS2 در `api/app/main.py` وصل باشد (`app.include_router(ws2_router)`، کار WS3).
```
make up && make demo
POST /api/v1/replay {"dataset": "demo/F2"}
POST /api/v1/alerts/ALR-0001/investigate     → Job (queued) → GET /api/v1/jobs/{id}
GET  /api/v1/incidents/INC-0001
POST /api/v1/incidents/INC-0001/confirm {"rank": 1}
POST /api/v1/incidents/INC-0001/propose-test → Job → GET /api/v1/incidents/INC-0001/proposed-test
POST /api/v1/tests/{test_id}/approve
GET  /api/v1/audit                            ← هر فراخوانی مدل با توکن و هزینه ریالی
```
