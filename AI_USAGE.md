# اعلام استفاده از ابزار و مدل هوش مصنوعی

طبق قوانین هم‌ساز، هر ابزار یا کد آماده‌ای که استفاده شده اینجا ثبت می‌شود.

## در محصول
| مدل / ابزار | نقش | منبع |
| --- | --- | --- |
| Qwen3-30B-A3B (Apache-2.0) | استخراج قاعده، ایجنت تحقیق، ساخت تست | درگاه AI آروان |
| GPT-OSS-120B | فقط مقایسه در ارزیابی ایجنت (`eval_agent.py --role compare`) | درگاه AI آروان |
| BGE-M3 (`Bge-m3` در درگاه) | embedding تیکت و حادثه | درگاه AI آروان |

## در توسعه
| تاریخ | WS | ابزار | چه چیزی |
| --- | --- | --- | --- |
| ۱۴۰۵-۰۹-۱۰ | همه | Claude (Anthropic) | طرح فنی، طراحی مقصد، جمع‌آوری داده عمومی، اسکلت ریپو، قراردادها |
| ۱۴۰۵-۰۹-۱۰ | WS4 | Claude Code | مولد داده مصنوعی لایه ۲ و تزریق F1..F5 (`sim/generate.py`)، بارگذار قالب تیکت، ground truth، تست‌ها، شناسنامه لایه ۲ |
| ۱۴۰۵-۰۹-۱۰ | WS4 | Claude Code | پایش (`api/app/immune/`): ingestion، بازپخش، oracle موقت، robust z، خوشه شکایت، ادغام هشدار، endpointها و تست‌ها |
| ۱۴۰۵-۰۹-۱۰ | WS4 | Claude Code | پنل تزریق خطا (`api/app/faults.py`) و هدف قابل انتخاب در مولد |
| ۱۴۰۵-۰۹-۱۰ | WS4 | Claude Code | رانر بنچمارک (`bench/run.py`، `make bench`)، قالب مجموعه کور، تست‌ها |
| ۱۴۰۵-۰۹-۱۰ | WS1 | Claude Code | ارزیاب DSL و whitelist فیلدها، کلیدهای F1..F5، شبیه‌ساز فروش سه‌نسخه‌ای، oracle مستقل، تولید ۱۷۰۴ تست و رانر پیش‌آزمون، مسیرهای rehearsals، تست‌ها |
| ۱۴۰۵-۰۹-۱۱ | WS3 | Claude Code | مدل داده (`models.py`) و مهاجرت اول Alembic، `db.py`، صف jobs و worker، ممیزی با زنجیره hash، احراز `X-API-Key`، health واقعی، تست‌ها روی Postgres، Postgres در CI |
| ۱۴۰۵-۰۹-۱۰ | WS2 | Claude Code | تست درگاه آروان، کلاینت `llm.py`، استخراج قاعده (`rehearsal/extract.py`)، ایجنت تحقیق و ۱۱ ابزار (`agent/`)، حادثه به تست و ذخیره (`memory/`)، endpointهای WS2 و تست‌ها |
| ۱۴۰۵-۰۹-۱۱ | WS3 | Claude Code | راهنمای استقرار آروان (`docs/DEPLOY.md`)، اسکریپت پشتیبان شبانه (`deploy/backup.sh`)، `PIP_INDEX_URL` در build، انتشار فقط پورت ۴۴۳ |
| ۱۴۰۵-۰۹-۱۱ | WS3 | Claude Code | `make demo` (`app/demo.py`): بازتولید داده دمو، بارگذاری سناریوها در دیتابیس، seederها، ممیزی؛ مهاجرت 0002؛ رفع mount پوشه sim در compose؛ تست‌ها |
| ۱۴۰۵-۰۹-۱۱ | WS3 | Claude Code | ثبت مسیر واقعی `GET /rulesets/{id}` (دیتابیس + قاعده‌نامه دمو WS1)، `RuleSet.to_schema/from_schema`، تست مسیرهای WS1 |
| ۱۴۰۵-۰۹-۱۱ | WS3 | Claude Code | بررسی ثبت مسیرهای WS4، رفع `make api-mock`/`worker`/`demo` محلی (PYTHONPATH برای `sim`)، `AEGIS_DEMO` در `.env.example`، تست احراز همه مسیرها |
| ۱۴۰۵-۰۹-۱۰ | WS2 | Claude Code | انتقال استخراج، تحقیق و ساخت تست به صف worker (`agent/jobs.py`، `memory/jobs.py`، `agent/service.py`) و تست‌های مسیر صف |
| ۱۴۰۵-۰۹-۱۰ | WS1 | Claude Code | اتصال پیش‌آزمون به دیتابیس و صف WS3، seeder دمو، اجرای تست‌های حافظه، EventOracle برای پایش، تست‌ها |
| ۱۴۰۵-۰۹-۱۰ | WS2 | Claude Code | اسکریپت ارزیابی ایجنت با مدل واقعی (`api/scripts/eval_agent.py`)، seederهای دمو (`memory/demo_circular.py`، `memory/demo_seed.py`)، بررسی embedding در probe، `LLM_NO_THINK` |
| ۱۴۰۵-۰۹-۱۰ | WS1 | Claude Code | پیش‌نویس بندهای ۴، ۶ و ۸ بخشنامه نمونه، نقل‌قول قواعد دمو، رفع اشکال اجرای worker، ترتیب seederهای دمو |
| ۱۴۰۵-۰۹-۱۰ | WS1 | Claude Code | بازبینی و قفل قواعد، تست حلقه کامل روی API، اتصال router WS2، oracle اصلی در پایش، معیار کشف پیش از عرضه در بنچ |
| ۱۴۰۵-۰۹-۱۰ | WS5 | Claude Code | اسکلت `web/` (Next.js 15، Tailwind v4، فونت محلی)، توکن‌های طراحی، نوع‌ها از OpenAPI، لایه `lib/api.ts` و polling job، Sidebar و Topbar، Dockerfile، صفحه‌های جای‌نگهدار |
| ۱۴۰۵-۰۹-۱۰ | WS5 | Claude Code | صفحه پیش‌آزمون (`web/app/rehearsal`): اجرا و polling job، حکم متوقف/آماده، نمودار شکست به تفکیک قاعده، جدول شکست، مقایسه سه نسخه، گزارش آمادگی |
| ۱۴۰۵-۰۹-۱۰ | WS5 | Claude Code | صفحه‌های پرونده حادثه، حافظه تست‌ها، پایش، بخشنامه و قواعد، پیشخوان، آزمایشگاه خطا، ردپا، ارزیابی، تنظیمات؛ هوک `useJob`؛ آزمون مرورگری مسیر دمو روی API واقعی |
| ۱۴۰۵-۰۹-۱۳ | WS3 | Claude | برنامه اجرایی `docs/ROADMAP.md`، پرامت `docs/AGENT_PROMPT.md` و فایل‌های وضعیت `docs/status/` برای چهار نفر |
| ۱۴۰۵-۰۹-۱۳ | WS5 | Claude Code (لواراک) | لو-۱ مرور رابط روی استک محلی با Playwright و ثبت issueها؛ لو-۲ وضعیت خالی، کند (پیام کندی و timeout) و خطا در همه صفحه‌ها، اسکریپت `web/scripts/ui-states/`؛ لو-۳ رفع issueهای مرور (bidi متن API، خلاصه بازپخش فارسی، خطای درگاه مدل در پرونده، کارت آخرین پیش‌آزمون، جدول همه هشدارها)؛ لو-۴ endpoint خواندنی `GET /api/v1/evaluation` از خروجی `make bench` و `eval_agent.py` و صفحه ارزیابی بدون عدد ثابت؛ لو-۵ انیمیشن رشد میله RTL، نمودار شکست راست‌به‌چپ و ممیزی رقم فارسی در همه صفحه‌ها |
| ۱۴۰۵-۰۹-۱۳ | WS4 (پایش) | Claude Code (لاوان) | مسیر هشدار قطعی در `api/app/immune/detector.py` (۳ مغایرت oracle در ۶۰ دقیقه، بدون حد ۱۰۰ رخداد) و تست‌های واحد و Hypothesis آن |
| ۱۴۰۵-۰۹-۱۳ | WS1، WS4 (پایش و بنچ) | Claude Code (لاوان) | تست‌های مرزی Hypothesis برای همه قواعد عمومی تعرفه (`sim/tests/test_oracle_edges.py`)، علت سناریوهای کشف‌نشده در `bench/README.md`، سنجش حجم ترافیک و اجرای محلی `make demo` |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاولار) | Claude Code | بررسی خودکار داده عمومی `sim/check_public.py` و تست آن (منبع، تاریخ برداشت، قیمت صحیح، سازگاری مالیات و قیمت هر گیگ، تعداد ردیف DATA_CARD)؛ ستون `retrieved` در سه CSV |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاولار) | Claude Code | فرم تطبیق دست‌اول کاتالوگ `data/catalog_verification.csv` و ابزار اعمالش `sim/catalog_verify.py` با تست (لر-۳، بخش کدی) |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاولار) | Claude Code | `audit_templates` در `sim/tickets/` و تست اعتبارسنجی قالب‌های تیکت `sim/tests/test_ticket_templates.py` (لر-۲؛ متن قالب‌ها را انسان می‌نویسد) |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاولار) | Claude Code | بازبینی داده لر-۸: جست‌وجوی شماره تلفن در همه فایل‌های ردیابی‌شده (`find_phone_numbers` و تست)، بخش «بازبینی داده» در `data/DATA_CARD.md` با اعداد `make seed` |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاولار) | Claude Code | گزینه `--subscribers` در `sim/generate.py` (پیشنهاد لا-۲) با تست؛ بازبینی اعداد دک لر-۹ در فایل وضعیت |
| ۱۴۰۵-۰۹-۱۲ | WS3 | Claude Code (علیرضا) | بررسی گام ۵ تا ۱۰ `docs/DEPLOY.md` با Docker واقعی، رفع `compose.yaml` (web، restart، npm mirror)، تست `test_compose.py`، تمرین پشتیبان و بازیابی |
| ۱۴۰۵-۰۹-۱۲ | WS3 | Claude Code (علیرضا) | اجرای محلی بنچمارک و `docs/RESULTS.md` (جدول اعداد اسلاید ۶ با منبع) |
| ۱۴۰۵-۰۹-۱۲ | WS3 | Claude Code (علیرضا) | متن اسلایدهای باقی‌مانده `docs/DECK_CONTENT.md` از `docs/RESULTS.md` و `docs/EVIDENCE.md` |
| ۱۴۰۵-۰۹-۱۲ | WS3 | Claude Code (علیرضا) | متن ویدیو ۵ دقیقه‌ای `docs/VIDEO_SCRIPT.md` |
| ۱۴۰۵-۰۹-۱۲ | WS3 | Claude Code (علیرضا) | اسکریپت ساخت و بررسی ZIP ارسال (`api/scripts/make_submission.py`، `make submission`) و تست‌هایش |
| ۱۴۰۵-۰۹-۱۲ | WS3 | Claude Code (علیرضا) | گزارش نهایی جلسه در `docs/status/علیرضا.md` |
| ۱۴۰۵-۰۹-۱۰ | همه | Claude Design | آرتیفکت کلیک‌پذیر مقصد صفحه‌ها (`design/`، `docs/DESIGN.md`) |
| ۱۴۰۵-۰۹-۱۰ | همه | Claude Docs | نسخه مرجع طرح فنی؛ `docs/PLAN.md` از آن export شده |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاولار) | Claude Code (علیرضا، حالت یک ایجنت) | ۱۰ قالب تیکت فارسی `sim/tickets/*.txt` (لر-۱)، تست اعتبار قالب‌ها، اعتبارسنجی قیمت کاتالوگ و دلیل هر ردیف (لر-۳)، شمارش تیکت‌ها در DATA_CARD (لر-۱۰)، بسته مصاحبه `docs/interviews/README.md` (لر-۱۲) |
| ۱۴۰۵-۰۹-۱۲ | WS4 (لاوان) | Claude Code (علیرضا، حالت یک ایجنت) | بازتولید بنچمارک (لا-۳)، گزینه `--subscribers` و اجرای حجم دوم (لا-۷)، endpoint سری زمانی پایش (لا-۸)، اندازه‌گیری پوشش (لا-۹)، اسکریپت و اندازه‌گیری کارایی پیش‌آزمون (لا-۱۰) |
| ۱۴۰۵-۰۹-۱۲ و ۱۳ | WS2، WS3 | Claude Code (علیرضا، حالت یک ایجنت) | `outcome` پرونده، رد شاهد با ردیف خارج از بازه، تست‌های خصمانه ایجنت (ع-۲۰)، تست دست‌کاری زنجیره ممیزی (ع-۲۳)، تولید خودکار RESULTS (ع-۲۱)، بررسی منبع اعداد دک و ویدیو (ع-۲۲)، به‌روزرسانی RESULTS، DECK_CONTENT و VIDEO_SCRIPT (ع-۱۰ تا ع-۱۲) |
| ۱۴۰۵-۰۹-۱۳ | WS5 (لواراک) | Claude Code (علیرضا، حالت یک ایجنت) | نمودار نرخ مغایرت پایش، اسکرین‌شات محلی (لو-۶)، تست e2e مسیر دمو با Playwright در CI (لو-۱۰)، بررسی دسترس‌پذیری با axe (لو-۹)، حالت ارائه `?present=1` (لو-۱۱) |
| ۱۴۰۵-۰۹-۱۳ | همه | Claude Code (علیرضا، حالت یک ایجنت) | منبع دوم حوادث با جستجوی وب (لر-۱۱)، پیام خطای فارسی API و رابط، مرور نهایی کد |
| ۱۴۰۵-۰۹-۱۴ | WS2، WS3 | Claude Code (علیرضا) | گرفتن کلید درگاه آروان از پنل، `make probe`، استک محلی، pin `opentelemetry-api<1.46`، اجرای `eval_agent.py` با مدل واقعی (main روی F1 تا F5، compare روی F1 و F2) و ادغام نتیجه، `make results`، اعداد ایجنت در `docs/DECK_CONTENT.md`، بازخورد روشن‌تر اصلاح تست در `memory/incident_to_test.py`، انتقال این جدول از فایل‌های وضعیت |
