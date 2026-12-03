# bench

ارزیابی با `make bench`. قواعد: `bench/CLAUDE.md`.

```
make bench                                  # API درون‌پردازه‌ای
AEGIS_API_URL=https://… make bench          # روی استقرار (کلید از AEGIS_API_KEY)
python -m bench.run --regen                 # اول data/generated/bench را از نو بساز
```

- اگر `data/generated/bench/` نبود، با `sim.generate --bench` ساخته می‌شود (۵ seed × normal و F1..F5، پوشه‌های بی‌نام `S01..S30`).
- هر سناریو با `POST /api/v1/replay` پخش و با `GET /api/v1/alerts` خوانده می‌شود؛ فقط همین اسکریپت `ground_truth.jsonl` را می‌خواند.
- شاخصی که endpointش هنوز ساخته نشده «اندازه‌گیری نشد» با کد HTTP گزارش می‌شود. مسیرهای POST صدا زده نمی‌شوند (کار واقعی راه می‌اندازند)؛ وجودشان از `/openapi.json` بررسی می‌شود.
- خروجی: `bench/out/report.md` و `bench/out/results.csv` (در .gitignore).

## قالب مجموعه کور (`data/blind/`، فقط صاحب WS4، هرگز کامیت نشود)

```
data/blind/
  ground_truth.jsonl      یک خط برای هر خطا
  <name>/                 پوشه سناریو با همان فایل‌های make seed:
    events.jsonl  tickets.jsonl  catalog.jsonl  catalog_changes.jsonl
    campaigns.json  domestic_services.jsonl  tariff_bands.jsonl
```

هر خط `ground_truth.jsonl` دست‌کم این‌ها را دارد (بقیه فیلدها اختیاری‌اند و در گزارش نمی‌آیند):

```json
{"scenario_id": "<name>", "family": null, "seed": 42, "fault_start": "2026-11-18T10:00:00Z",
 "first_affected_at": "2026-11-18T10:05:00Z", "expected_where": "monitor",
 "impact_irr": 12345000, "affected_events": 321}
```

- `scenario_id` همان نام پوشه است و API آن را با `blind/<name>` پخش می‌کند. پس نام پوشه نباید چیزی درباره خطا بگوید.
- یک راه ساخت: `make seed` و کپی `data/generated/demo/normal/` به `data/blind/<name>/`، بعد ویرایش رخدادها با اسکریپتی که خودش داخل `data/blind/` می‌ماند.
- گزارش فقط عدد تجمیعی مجموعه کور را می‌نویسد، نه شرح خطاها.

## سناریوهای کشف‌نشده در پایش (اجرای محلی، پس از مسیر قطعی PR #17)

اجرای `python -m bench.run` روی `ws4/deterministic-alert` (کامیت `99bb2fe`)، داده `sim.generate --bench` با seed ۴۲ تا ۴۶، **بدون قالب تیکت** (لر-۱ هنوز نیامده). پس سیگنال موج شکایت در این اجرا صفر تیکت داشت و فقط دو سیگنال قطعی و آماری سنجیده شد. این بخش بعد از لر-۲ دوباره اجرا و به‌روز می‌شود (لا-۳).

| سناریو | خانواده | محل مورد انتظار | علت کشف‌نشدن در پایش |
| --- | --- | --- | --- |
| S03، S14، S17، S28، S29 | F1 | پیش‌آزمون | پیش از عرضه ۵ از ۵ متوقف شد. در پایش فقط ۱ تا ۵ رخداد خارج از بازه (band) می‌رسد، که به ۳ مغایرت در ۶۰ دقیقه نمی‌رسد. این رفتار درست است: F1 کار پیش‌آزمون است. |
| S30 | F3 | پایش | ۲۷ مغایرت قطعی قیمت در ۷ روز (اثر ۱٬۸۲۷٬۳۳۶ ریال) که هیچ‌وقت ۳ تا در ۶۰ دقیقه جمع نمی‌شوند. نرخ مغایرت در هر پنجره هم robust z را از ۴ بالاتر نمی‌برد. **بگ نیست:** خطای کم‌نرخ و پایدار، با حجم کم ترافیک مصنوعی (حدود ۱٫۶ رخداد قیمت در هر پنجره ۱۵ دقیقه‌ای) زیر هر دو آستانه می‌ماند. آستانه برای این سناریو تغییر نکرد. |

هشدار اشتباه روی ۵ سناریوی سالم (S08، S15، S19، S22، S24): صفر.
