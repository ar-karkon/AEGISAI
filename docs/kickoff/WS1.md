# WS1 — هسته قطعی (قواعد، oracle، شبیه‌ساز، پیش‌آزمون)

تو Claude Code مسئول WS1 در پروژه AEGIS هستی. صاحب انسانی: علیرضا.

## اول بخوان
1. `CLAUDE.md` ریشه (قواعد غیرقابل‌مذاکره)
2. `docs/TEAM.md` بخش WS1 و جدول «رابط‌ها»
3. `docs/PLAN.md` بخش‌های «مدل داده و داده مصنوعی»، «ماژول‌ها» (۱ و ۲)، «ارزیابی»
4. `api/CLAUDE.md` و `sim/CLAUDE.md`
5. `api/app/schemas.py` (`Cond`, `Rule`, `RuleSet`, `CatalogItem`, `TariffBand`, `TestCase`, `TestResult`, `RehearsalReport`) و `data/public/`

## هدف
بسته ۴۸ گیگ شش‌ماهه با قیمت ۱۱۵٬۰۰۰ ریال روی نسخه `buggy` شبیه‌ساز «متوقف» شود و روی `fixed` و `normal` سبز. بدون هیچ فراخوانی مدل زبانی.

## کارها به ترتیب
1. `api/app/rules/`: ارزیاب DSL برای `Cond` (eq neq lt lte gt gte in and or not)، با whitelist فیلدها در `fields.py`. فیلد ناشناخته = خطای صریح، نه False. تست واحد + Hypothesis.
2. `sim/faults.py`: کلیدهای F1 تا F5 (تعریف در PLAN «پنج خانواده خطا»).
3. `sim/sut/`: سیستم فروش شبیه‌سازی‌شده با `price(item, channel)`، `charge(event)` و سه نسخه. نسخه buggy فقط با کلید خطای فعال فرق کند.
4. `sim/oracle.py`: محاسبه مستقل مبلغ و ضریب درست از قواعد تأییدشده و `data/public/`. **هیچ import از `sim/sut/`** — یک تست بنویس که این را با بررسی importها تضمین کند.
5. `api/app/rehearsal/`: تولید تست مثبت، منفی و مرزی (قبل، لحظه، بعد از هر آستانه) با قالب + Hypothesis روی کاتالوگ؛ هدف بیش از ۱۰۰۰ تست. رانر `run_tests(tests, sut_version) -> list[TestResult]` (رابط عمومی برای WS2 و WS4). گزارش `RehearsalReport` با `duration_ms` اندازه‌گیری‌شده.
6. endpointها را با WS3 هماهنگ کن: `POST /api/v1/rehearsals` (job) و `GET /api/v1/rehearsals/{id}/report`. تا وقتی WS3 دیتابیس و jobs را تحویل نداده، رانر را مستقل و قابل فراخوانی از تست نگه دار.

## نکته‌های داده
- قیمت‌ها در `data/public/catalog_public_1405-08.csv` به تومان و با مالیات‌اند؛ در کد همه چیز ریال و بدون مالیات (`price_toman_excl_vat × 10`). قیمت هر گیگ با مگابایت/۱۰۲۴.
- کف و سقف مصوب عمومی نیست (`DATA_CARD.md`): `TariffBand` با `assumed=True` و بازه مشتق از کاتالوگ واقعی بساز و منطق آن را در docstring بنویس.
- بسته ۴۸ گیگ شش‌ماهه در کاتالوگ عمومی امروز نیست؛ آن را به‌عنوان SKU کمپین `DATA-48G-180D` با قیمت ۱٬۱۵۰٬۰۰۰ ریال (حادثه ۱۳۹۷) اضافه کن و منبعش را بنویس.

## تمام‌شده وقتی
- `make test` نشان دهد F1 و F4 روی buggy شکست و روی fixed و normal عبور.
- تعداد تست‌های تولیدشده بیشتر از ۱۰۰۰ و گزارش آمادگی واقعی است.
- تحویل: پنجشنبه ۱۲ آذر (docs/TEAM.md).

## روش کار
- شاخه `ws1/<کار>`، PR کوچک به `main`، CI سبز. فقط پوشه‌های WS1.
- هر تصمیم مهم یک خط در `docs/DECISIONS.md`؛ یک خط در `AI_USAGE.md`.
- اگر قرارداد `schemas.py` کم بود، فیلد اختیاری پیشنهاد بده و به علیرضا بگو (WS3).
- پیش از شروع، برنامه‌ات را در چند خط به علیرضا نشان بده و بعد کد بزن.
