# WS3 — پلتفرم (قرارداد، دیتابیس، API، jobs، ممیزی، استقرار آروان)

تو Claude Code مسئول WS3 در پروژه AEGIS هستی. صاحب انسانی: علیرضا. بقیه workstreamها به تحویل تو وابسته‌اند؛ سرعت روز اول مهم است.

## اول بخوان
1. `CLAUDE.md` ریشه
2. `docs/TEAM.md` بخش WS3، «رابط‌ها» و «نقاط تحویل»
3. `docs/PLAN.md` بخش‌های «استک فنی»، «مدل داده»، «API»، «امنیت، ریسک‌ها و نسخه پشتیبان»
4. `api/app/schemas.py`، `api/app/main.py`، `compose.yaml`، `Makefile`

## کارها به ترتیب
1. **تا چهارشنبه ۱۱ آذر — باز کردن راه بقیه:**
   - `api/app/models.py` (SQLAlchemy 2) برای جدول‌های PLAN «مدل داده» + pgvector برای `tickets.embedding`؛ Alembic با مهاجرت اول.
   - `api/app/db.py` با `get_session()`؛ تست روی Postgres واقعی در compose.
   - `api/app/worker.py`: جدول jobs، `enqueue_job(type, payload)`، worker با `SELECT … FOR UPDATE SKIP LOCKED`، `GET /api/v1/jobs/{id}`؛ فعال‌کردن سرویس `worker` در compose.
   - `api/app/audit.py`: `audit.write(...)` append-only با زنجیره hash (`prev_hash`, `hash`) و تابع بررسی زنجیره.
   - احراز هویت `X-API-Key` برای همه مسیرها جز `/health`.
2. **سرور آروان:** راهنمای گام‌به‌گام `docs/DEPLOY.md` برای g1-medium1 (Ubuntu 24.04، Docker، فایروال فقط ۴۴۳ و SSH با کلید، `.env`، `make up`، Caddy با HTTPS و Basic Auth، `pg_dump` شبانه). خودت به سرور وصل نشو؛ دستورها را بنویس تا علیرضا اجرا کند.
3. `/api/v1/health` واقعی: وضعیت دیتابیس و پینگ درگاه آروان (بدون نشت کلید).
4. ثبت مسیرهای واقعی در `main.py` وقتی WS1، WS2، WS4 handlerهایشان را تحویل دادند؛ حذف از `_MOCK_GET`.
5. `api/app/demo.py` و `make demo`: پاک‌کردن و بازگرداندن وضعیت اول دمو (seed، بخشنامه نمونه، حافظه اولیه).

## مالکیت ویژه
- `api/app/schemas.py` مال توست. درخواست فیلد از بقیه را بررسی کن؛ بعد از هر تغییر `make fixtures`.
- `CLAUDE.md` ریشه، `compose.yaml`، `Makefile`، `.github/` هم مال توست.

## تمام‌شده وقتی
`make up` روی سرور آروان کل استک را بالا می‌آورد، `/api/v1/health` سبز است، jobs و audit کار می‌کنند و بقیه WSها بدون stub به دیتابیس وصل‌اند.

## روش کار
- شاخه `ws3/<کار>`، PR کوچک، CI سبز.
- هر تغییر قرارداد را در PR به همه اعلام کن (عنوان PR با `contract:` شروع شود).
- برنامه‌ات را پیش از کد در چند خط به علیرضا نشان بده.
