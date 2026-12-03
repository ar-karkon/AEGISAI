# تقسیم کار — سه نفر، پنج workstream، چند Claude Code

هر workstream (WS) یک صاحب انسانی، یک یا چند جلسه Claude Code، یک شاخه و یک مجموعه پوشه دارد. Claude Code هر WS فقط پوشه‌های خودش را تغییر می‌دهد. تعامل بین WSها فقط از راه **قراردادها** است (`api/app/schemas.py`، تابع‌های عمومی ذکرشده در جدول «رابط‌ها»، و `contracts/fixtures/`).

> **به‌روزرسانی:** از این پس صاحب هر پوشه و کارها طبق جدول «اعضا و مالکیت» در `docs/ROADMAP.md` است (علیرضا، لاوان، لاولار، لواراک). پوشه‌های هر WS همان است که این‌جا آمده؛ فقط پایش و بنچمارک (`api/app/immune/`، `api/app/faults.py`، `bench/`) به لاوان رفته. اگر این فایل با ROADMAP فرق داشت، ROADMAP ملاک است.

## نمای کلی

| WS | نام | صاحب | پوشه‌ها | شاخه |
| --- | --- | --- | --- | --- |
| WS1 | هسته قطعی: قواعد، oracle، شبیه‌ساز، پیش‌آزمون | علیرضا · Claude Code #1 | `api/app/rules/`, `api/app/rehearsal/` (به‌جز `extract.py`), `sim/oracle.py`, `sim/sut/`, `sim/faults.py` | `ws1/*` |
| WS2 | AI و ایجنت: کلاینت مدل، استخراج قاعده، ایجنت تحقیق، حادثه به تست | علیرضا · Claude Code #2 | `api/app/llm.py`, `api/app/rehearsal/extract.py`, `api/app/agent/`, `api/app/memory/` | `ws2/*` |
| WS3 | پلتفرم: قرارداد، دیتابیس، API، jobs، ممیزی، استقرار آروان | علیرضا · Claude Code #3 | `api/app/schemas.py`, `api/app/models.py`, `api/app/main.py`, `api/app/worker.py`, `api/app/audit.py`, `api/app/demo.py`, `api/migrations/`, `compose.yaml`, `Caddyfile`, `.github/`, `Makefile` | `ws3/*` |
| WS4 | داده، پایش و ارزیابی | محمدمهدی · Claude Code | `sim/generate.py`, `sim/tickets/`, `data/`, `api/app/immune/`, `api/app/faults.py`, `bench/` | `ws4/*` |
| WS5 | رابط کاربری | سحر · Claude Code | `web/` | `ws5/*` |

مشترک (هرکس با PR): `docs/`, `README.md`, `AI_USAGE.md`. فقط WS3: `CLAUDE.md` ریشه.

علیرضا می‌تواند WS1 تا WS3 را در سه جلسه موازی Claude Code (سه پنجره، سه شاخه) جلو ببرد. ترتیب پیشنهادی روز اول: WS3 (دیتابیس و jobs) نصف روز، بعد WS1 و WS2 موازی.

## WS1 — هسته قطعی

**هدف:** بسته ۴۸ گیگ با قیمت یک‌دهم روی نسخه `buggy` شبیه‌ساز «متوقف» شود و روی `fixed` سبز. بدون هیچ فراخوانی مدل زبانی.

- `api/app/rules/`: ارزیاب DSL (حدود ۲۰۰ خط)، whitelist فیلدها (`fields.py`)، بارگذاری `RuleSet`. شرط‌ها: `eq neq lt lte gt gte in and or not` (PLAN «موتور قواعد»).
- `sim/oracle.py`: مبلغ و ضریب درست از روی قواعد تأییدشده و داده عمومی. **هیچ import از `sim/sut/`.**
- `sim/sut/`: سیستم فروش شبیه‌سازی‌شده با سه نسخه `normal`، `buggy`، `fixed` و کلید هر خانواده خطا (F1 تا F5) در `sim/faults.py`.
- `api/app/rehearsal/`: تولید تست مثبت، منفی و مرزی با قالب + Hypothesis (بیش از ۱۰۰۰ تست روی ۲۰۰ بسته)، اجرای `expected = oracle(...)` در برابر `actual = sut(...)`، گزارش آمادگی عرضه (`RehearsalReport`).
- **تمام‌شده وقتی:** `pytest` نشان دهد F1 و F4 روی buggy شکست و روی fixed و normal عبور؛ `POST /api/v1/rehearsals` و `GET …/report` واقعی است.

## WS2 — AI و ایجنت

**هدف:** بخشنامه فارسی به قاعده با بند مرجع؛ هشدار به پرونده با ۳ فرضیه و شاهد؛ حادثه تأییدشده به تست معتبر.

- `api/app/llm.py`: یک کلاینت روی SDK `openai` با `base_url` آروان؛ قرارداد در docstring همان فایل. اول یک تست دودقیقه‌ای: آیا Qwen3 روی آروان JSON ساخت‌یافته فارسی قابل اعتماد می‌دهد؟ نتیجه را در `docs/DECISIONS.md` بنویس.
- `api/app/rehearsal/extract.py`: بند به قاعده با JSON Schema؛ بدون بند مرجع رد؛ عبارت مبهم `unresolved`.
- `api/app/agent/`: ماشین وضعیت Triage → Plan → Tool → Check → Review؛ ۱۱ ابزار فقط‌خواندنی (PLAN «یازده ابزار»)؛ بودجه ۱۲ ابزار و ۵ دقیقه؛ هر ردیف خروجی ابزار شناسه `ev_…`؛ ادعای بدون شاهد را کد حذف می‌کند.
- `api/app/memory/`: ساخت تست given/when/expect از حادثه؛ اعتبارسنجی با رانر WS1 روی سه نسخه؛ حداکثر ۲ بار اصلاح.
- **تمام‌شده وقتی:** روی سناریوی F2، فرضیه رتبه ۱ «سرویس داخلی ثبت‌نشده» است و تست ساخته‌شده روی buggy شکست و روی fixed عبور می‌کند.

## WS3 — پلتفرم

**هدف:** همه بتوانند روی یک دیتابیس و یک API مشترک کار کنند و سیستم با یک دستور روی سرور آروان بالا بیاید.

- `api/app/models.py` + Alembic: جدول‌های PLAN «مدل داده». pgvector برای embedding.
- `api/app/worker.py`: جدول jobs با `SELECT … FOR UPDATE SKIP LOCKED`؛ `GET /api/v1/jobs/{id}`.
- `api/app/audit.py`: لاگ append-only با زنجیره hash؛ هر تأیید، هر tool call و هر فراخوانی مدل با توکن و هزینه ریالی.
- `api/app/main.py`: مسیرهای واقعی جای stubها؛ احراز هویت `X-API-Key`.
- `api/app/demo.py`: `make demo` همه چیز را به وضعیت اول دمو برمی‌گرداند.
- استقرار: سرور g1-medium1 آروان، `make up`، Caddy با HTTPS و Basic Auth، `pg_dump` شبانه.
- **تمام‌شده وقتی:** `make up` روی سرور، `/api/v1/health` سبز با وضعیت دیتابیس و درگاه آروان.

## WS4 — داده، پایش و ارزیابی

**هدف:** داده‌ای که داور باور کند، هشداری که خطای F2 را با اثر مالی بگیرد، و عددهای واقعی اسلاید ۵ و ۶.

- `data/`: تطبیق قیمت‌های همراه اول و رایتل با منبع رسمی (اپ همراه من، سایت رایتل) و به‌روزرسانی `DATA_CARD.md`.
- `sim/generate.py` (`make seed`): لایه ۲ رفتاری با seed=42، کالیبره با `data/public/`؛ ۶ کمپین، ۳۰ روز، حدود ۵۰ هزار رخداد، حدود ۳ هزار تیکت فارسی از `sim/tickets/` (قالب‌های نوشته تیم).
- `api/app/immune/`: بازپخش به ترتیب زمان ورود، کنترل قطعی (با oracle از WS1)، robust z روی پنجره ۱۵ دقیقه، خوشه شکایت با BGE-M3 (embedding از کلاینت WS2)، ادغام هشدارهای هم‌ریشه.
- `api/app/faults.py`: پنل تزریق خطا (`POST /api/v1/faults`) — فقط در محیط دمو.
- **مجموعه کور:** ۱۰ خطای جدید بیرون از F1 تا F5، در `data/blind/` که در `.gitignore` است. **به‌هیچ‌وجه در ریپو یا در اختیار Claude Code بقیه قرار نگیرد.**
- `bench/` (`make bench`): ۲۵ سناریو + مجموعه کور، مقایسه با `ground_truth.jsonl`، خروجی `bench/out/report.md` و `results.csv`.
- **تمام‌شده وقتی:** بازپخش F2 هشدار ALR با اثر مالی می‌دهد و `make bench` جدول PLAN «ارزیابی» را با عدد واقعی پر می‌کند.

## WS5 — رابط کاربری

**هدف:** همان ظاهر و رفتار آرتیفکت مقصد، روی API واقعی.

- `web/`: Next.js 15، TypeScript، Tailwind، shadcn/ui، Recharts، Vazirmatn، RTL.
- منبع ظاهر: `design/screens/*.dc.html` و `docs/DESIGN.md` (نقشه صفحه به مسیر و endpoint).
- تا آماده‌شدن بک‌اند با `make api-mock` کار کن؛ نوع‌های TypeScript را از `contracts/fixtures/` یا OpenAPI (`/openapi.json`) بساز.
- **تمام‌شده وقتی:** مسیر دمو پنج‌دقیقه‌ای (PLAN «سناریوی دمو») بدون داده دستی روی API واقعی اجرا شود.

## رابط‌ها بین workstreamها

| تولیدکننده | مصرف‌کننده | رابط |
| --- | --- | --- |
| WS3 | همه | `schemas.py`، `models.py`، `get_session()`، `enqueue_job()`، `audit.write()` |
| WS1 | WS2، WS4 | `oracle.expected(event_or_item, ruleset)`، `rehearsal.run_tests(tests, sut_version) -> list[TestResult]` |
| WS2 | WS4 | `llm.embed(texts) -> list[list[float]]` |
| WS4 | WS2 | جدول‌های `events`، `tickets`، `alerts` پر شده؛ `immune.open_alerts()` |
| WS4 | WS1 | `sim/faults.py` کلیدهای F1..F5 را WS1 می‌سازد؛ WS4 فقط از آن استفاده می‌کند |
| همه | WS5 | endpointهای `docs/PLAN.md` با پاسخ مطابق `schemas.py` |

تا وقتی یک رابط آماده نیست، مصرف‌کننده یک stub موقت در پوشه خودش می‌نویسد و در PR ذکر می‌کند.

## نقاط تحویل (سه‌شنبه ۱۰ آذر تا جمعه ۲۰ آذر)

| تاریخ | تحویل | WS |
| --- | --- | --- |
| چهارشنبه ۱۱ | قرارداد v1 ثابت؛ دیتابیس و jobs؛ سرور آروان بالا؛ تست Qwen3 روی درگاه | WS3، WS2 |
| پنجشنبه ۱۲ | F1 روی buggy متوقف، روی fixed سبز | WS1 |
| جمعه ۱۳ (ذخیره) | داده مصنوعی کامل + تطبیق قیمت‌ها + ۱۰ خطای کور | WS4 |
| شنبه ۱۴ | بخشنامه فارسی → قاعده تأییدشده → پیش‌آزمون؛ صفحات پیشخوان، بخشنامه، پیش‌آزمون روی mock | WS2، WS5 |
| یکشنبه ۱۵ | بازپخش F2 → هشدار با اثر مالی → پرونده ایجنت | WS4، WS2 |
| دوشنبه ۱۶ | **حلقه کامل یک بار از اول تا آخر**؛ تست از حادثه معتبر | همه |
| سه‌شنبه ۱۷ | `make bench` با عدد واقعی؛ همه صفحات روی API واقعی | WS4، WS5 |
| چهارشنبه ۱۸ | فریز کد، تگ `v0.1`، ضبط ویدیو با `make demo` | همه |
| پنجشنبه ۱۹ | اسلایدها با عدد واقعی، PDF، ZIP، ارسال | علیرضا |
| جمعه ۲۰ | فقط حاشیه امن؛ مهلت ۲۳:۵۹ | — |

دروازه‌های تصمیم (اگر نرسید) در PLAN «برنامه روزبه‌روز» آمده است.

## روال کار روزانه

- هر روز یک جلسه ۱۵ دقیقه‌ای: چه رسید، چه چیزی رابط دیگری را معطل کرده.
- هر WS حداقل یک PR در روز به `main`. علیرضا PRها را مرور و merge می‌کند.
- هر Claude Code پیش از شروع: `git pull`، خواندن `CLAUDE.md` ریشه، بخش WS خودش در همین فایل، `CLAUDE.md` پوشه‌اش، و بخش مربوط در `docs/PLAN.md`.
- تصمیم فنی مهم (مثلاً «tool calling بومی کار نکرد») → یک خط در `docs/DECISIONS.md`.
