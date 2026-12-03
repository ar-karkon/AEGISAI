# استقرار روی سرور آروان (g1-medium1)

راهنمای گام‌به‌گام برای علیرضا. هر بلوک دستور را روی ماشینی که بالای آن نوشته شده اجرا کن. Claude Code به سرور وصل نمی‌شود؛ اگر گامی خطا داد، خروجی را برایش بفرست.

> **بررسی‌شده (۱۴۰۵-۰۹-۱۲، شاخه `ws3/deploy-check`):** گام‌های ۵ تا ۱۰ روی Ubuntu 24.04 با Docker و Compose واقعی از یک clone تازه اجرا شدند: `make up` (هر شش سرویس)، `/api/v1/health`، `401` بدون رمز، `audit/verify`، صفحه اصلی `200`، `make demo`، `make demo-status`، `deploy/backup.sh` و هر دو بازیابی بخش ۱۰. گام‌های ۱ تا ۴ و ۷ (پنل آروان، SSH، DNS) فقط روی سرور واقعی امتحان می‌شوند.

**نتیجه نهایی:** `https://<دامنه>` با رمز دمو باز می‌شود و `/api/v1/health` برای `db` و `arvan_gateway` سبز است. `pg_dump` هر شب اجرا می‌شود. روی سرور فقط پورت ۴۴۳ و SSH باز است.

| بخش | چه چیزی | زمان تقریبی |
| --- | --- | --- |
| ۰ | پیش‌نیازها | — |
| ۱ تا ۳ | ساخت سرور، فایروال، SSH | ۱۵ دقیقه |
| ۴ | نصب Docker و بررسی دسترسی به registry و PyPI | ۱۰ دقیقه |
| ۵ تا ۸ | کد، `.env`، DNS، `make up` | ۲۰ دقیقه |
| ۹ و ۱۰ | پشتیبان شبانه و تمرین بازیابی | ۱۵ دقیقه |
| ۱۱ و ۱۲ | کار روزمره و عیب‌یابی | — |

## ۰. پیش‌نیازها

- حساب آروان‌کلاد با کیف پول شارژشده.
- **درگاه AI** ساخته شده، با مدل‌های Qwen3 30B A3B، gpt-oss-120b و BGE-M3. آدرس درگاه و کلید را دم دست داشته باش.
- یک **دامنه یا زیردامنه** (مثلاً `aegis.example.ir`) که بتوانی رکورد A آن را تنظیم کنی. Caddy برای گواهی HTTPS معتبر به دامنه نیاز دارد. بدون دامنه هم کار می‌کند، ولی مرورگر هشدار گواهی می‌دهد (بخش ۷).
- یک کلید SSH روی لپ‌تاپ. اگر نداری:

لپ‌تاپ:
```bash
ssh-keygen -t ed25519 -C aegis-admin
```

## ۱. ساخت سرور

در پنل آروان: **ابر خصوصی (سرور ابری) ← ایجاد سرور**

- منطقه: نزدیک‌ترین دیتاسنتر تهران.
- سیستم‌عامل: **Ubuntu 24.04**.
- مشخصات: **g1-medium1** (۴ هسته، ۱۲ گیگ حافظه، ۷۵ گیگ دیسک).
- دسترسی: **کلید SSH**. محتوای `~/.ssh/id_ed25519.pub` لپ‌تاپ را بچسبان. ورود با رمز را انتخاب نکن.
- آدرس IP عمومی سرور را یادداشت کن. در ادامه به جای `SERVER_IP` همین را بگذار.

## ۲. فایروال

**مهم:** Docker برای پورت‌هایی که منتشر می‌کند، قواعد `ufw` را دور می‌زند. پس **فایروال ابری آروان** (گروه امنیتی) دیوار اصلی است و `ufw` فقط لایه دوم.

در پنل آروان، برای سرور یک گروه امنیتی بساز با این قواعد ورودی:

| پروتکل | پورت | مبدأ |
| --- | --- | --- |
| TCP | 22 | فقط IP خودت (یا IP اعضای تیم) |
| TCP | 443 | همه |

بقیه ورودی‌ها بسته. پورت ۸۰ لازم نیست، چون Caddy گواهی را از راه ۴۴۳ می‌گیرد. Postgres هیچ پورتی منتشر نمی‌کند و فقط داخل شبکه Compose در دسترس است.

## ۳. ورود و سخت‌کردن SSH

لپ‌تاپ:
```bash
ssh ubuntu@SERVER_IP
```

اگر کاربر پیش‌فرض تصویر `ubuntu` نبود، همان نامی را بگذار که پنل نشان می‌دهد (گاهی `root`).

سرور:
```bash
sudo apt-get update && sudo apt-get -y upgrade
sudo timedatectl set-timezone UTC
```

ورود با رمز و ورود مستقیم root را ببند. پیش از بستن پنجره فعلی، از یک پنجره دوم ورود با کلید را امتحان کن.

سرور:
```bash
sudo tee /etc/ssh/sshd_config.d/90-aegis.conf >/dev/null <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
EOF
sudo sshd -t && sudo systemctl reload ssh
```

لایه دوم فایروال:

سرور:
```bash
sudo ufw allow OpenSSH
sudo ufw allow 443/tcp
sudo ufw --force enable
sudo ufw status
```

## ۴. نصب Docker و بررسی دسترسی بیرونی

از سرور ایران، Docker Hub و مخزن apt خود Docker ممکن است در دسترس نباشند. برای همین Docker را از **بسته‌های خود اوبونتو** نصب می‌کنیم، که از آینه‌های داخلی هم می‌آیند و به `download.docker.com` نیاز ندارند.

سرور:
```bash
sudo apt-get install -y docker.io docker-compose-v2 docker-buildx make git rclone
sudo usermod -aG docker "$USER"
```

`docker-buildx` لازم است: Compose نسخه اوبونتو ۲۴.۰۴ (2.40) بدون buildx ایمیج نمی‌سازد و `make up` با خطای «compose build requires buildx» می‌ایستد. بسته `docker.io` آن را فقط پیشنهاد می‌کند، نصب نمی‌کند.

یک بار خارج شو و دوباره وارد شو تا عضویت گروه `docker` اعمال شود. بعد:

سرور:
```bash
docker version && docker compose version && docker buildx version
```

**آینه Docker Hub.** آروان یک آینه Docker Hub دارد (`docker.arvancloud.ir`). آدرس را پیش از استفاده با مستندات فعلی آروان تطبیق بده.

سرور:
```bash
sudo tee /etc/docker/daemon.json >/dev/null <<'EOF'
{ "registry-mirrors": ["https://docker.arvancloud.ir"] }
EOF
sudo systemctl restart docker
docker info | grep -A1 "Registry Mirrors"
```

**آزمون دسترسی.** هر چهار ایمیج پروژه باید pull شوند:

سرور:
```bash
docker pull pgvector/pgvector:pg16
docker pull python:3.12-slim
docker pull caddy:2
docker pull node:22-alpine
```

اگر pull خطای 403 یا timeout داد، آینه دیگری را جای آدرس بالا در `daemon.json` بگذار (هر آینه Docker Hub که از سرور در دسترس است) و دوباره امتحان کن.

**PyPI.** ساخت ایمیج API بسته‌های پایتون را از PyPI می‌گیرد:

سرور:
```bash
curl -s -o /dev/null -w '%{http_code}\n' https://pypi.org/simple/fastapi/
```

اگر `200` نبود، در گام ۶ متغیر `PIP_INDEX_URL` را در `.env` روی یک آینه PyPI در دسترس بگذار. `compose.yaml` آن را به build می‌دهد.

**npm.** ساخت ایمیج رابط (`web/`) بسته‌های Node را از npm می‌گیرد:

سرور:
```bash
curl -s -o /dev/null -w '%{http_code}\n' https://registry.npmjs.org/next
```

اگر `200` نبود، در گام ۶ متغیر `NPM_CONFIG_REGISTRY` را روی یک آینه npm در دسترس بگذار. `compose.yaml` آن را به build رابط می‌دهد.

## ۵. گرفتن کد

ریپو خصوصی است. روی سرور یک **deploy key فقط‌خواندنی** بساز:

سرور:
```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/aegis_deploy -C aegis-server
cat ~/.ssh/aegis_deploy.pub
```

در GitHub: **ریپو ← Settings ← Deploy keys ← Add deploy key**. خروجی بالا را بچسبان و تیک «Allow write access» را **نزن**.

سرور:
```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
  IdentityFile ~/.ssh/aegis_deploy
  IdentitiesOnly yes
EOF
sudo mkdir -p /opt/aegis && sudo chown "$USER" /opt/aegis
git clone git@github.com:ar-karkon/AEGISAI.git /opt/aegis
cd /opt/aegis
```

اگر `github.com` از سرور در دسترس نبود، روی لپ‌تاپ `git bundle create aegis.bundle --all` بساز، با `scp` به سرور بفرست و از آن clone کن.

## ۶. فایل `.env`

`.env` فقط روی سرور است و هرگز کامیت نمی‌شود (`.gitignore` آن را کنار می‌گذارد).

سرور:
```bash
cd /opt/aegis
cp .env.example .env
chmod 600 .env
```

دو مقدار تصادفی بساز:

سرور:
```bash
openssl rand -hex 32
openssl rand -base64 24
```

اولی برای `AEGIS_API_KEY` است و دومی برای `POSTGRES_PASSWORD`.

hash رمز دمو، یعنی رمزی که داورها در مرورگر وارد می‌کنند:

سرور:
```bash
docker run --rm -it caddy:2 caddy hash-password
```

بعد `.env` را با `nano .env` پر کن:

| متغیر | مقدار |
| --- | --- |
| `ARVAN_BASE_URL` | آدرس درگاه AI از پنل (به `/v1` ختم می‌شود) |
| `ARVAN_API_KEY` | کلید درگاه AI |
| `AEGIS_API_KEY` | خروجی اول `openssl` |
| `POSTGRES_PASSWORD` | خروجی دوم `openssl` |
| `AEGIS_DOMAIN` | دامنه، مثلاً `aegis.example.ir` |
| `DEMO_USER` | نام کاربری دمو، مثلاً `demo` |
| `DEMO_PASS_HASH` | hash بالا، **داخل تک‌کوتیشن**: `DEMO_PASS_HASH='$2a$14$...'` |
| `AEGIS_MOCK` | `0` |
| `PIP_INDEX_URL` | فقط اگر در گام ۴ دسترسی به PyPI نبود |
| `NPM_CONFIG_REGISTRY` | فقط اگر در گام ۴ دسترسی به npm نبود |

تک‌کوتیشن دور hash لازم است. بدون آن، Compose علامت‌های `$` را متغیر می‌خواند و رمز خراب می‌شود.

**`POSTGRES_PASSWORD` را بعد از اولین `make up` عوض نکن.** Postgres رمز را فقط هنگام ساخت volume می‌خواند.

بدون `AEGIS_API_KEY` و `DEMO_PASS_HASH`، compose عمداً بالا نمی‌آید.

## ۷. DNS

نزد ارائه‌دهنده دامنه یک رکورد **A** بساز: `aegis.example.ir → SERVER_IP`. اگر DNS روی آروان است، **پروکسی یا CDN را برای این رکورد خاموش کن** تا Caddy خودش گواهی بگیرد.

لپ‌تاپ:
```bash
dig +short aegis.example.ir
```

باید `SERVER_IP` را برگرداند.

**بدون دامنه:** `AEGIS_DOMAIN=SERVER_IP` بگذار. Caddy گواهی داخلی خودش را می‌سازد و مرورگر هشدار می‌دهد. برای تمرین کافی است، برای داوری نه.

## ۸. بالا آوردن

سرور:
```bash
cd /opt/aegis
make up
docker compose ps
```

ترتیب بالا آمدن سرویس‌ها:

1. `db` سالم (healthy) می‌شود.
2. `migrate` مهاجرت‌ها را اجرا می‌کند و با `Exited (0)` تمام می‌شود.
3. `api`، `worker` و `web` بالا می‌آیند.
4. `caddy` گواهی را می‌گیرد.

اولین `make up` چند دقیقه طول می‌کشد، چون ایمیج API و رابط ساخته می‌شوند (روی ماشین آزمون حدود ۱ دقیقه برای رابط). `migrate` باید `Exited (0)` باشد و بقیه `Up`.

لپ‌تاپ:
```bash
curl -s -u demo https://aegis.example.ir/api/v1/health
```

curl رمز دمو را می‌پرسد؛ رمز را در خود دستور ننویس تا در تاریخچه shell نماند. خروجی باید `"ok": true` باشد، با سه سرویس `api`، `db` و `arvan_gateway`. Basic Auth جلوی همه مسیرهاست، حتی سلامت؛ فقط API از داخل شبکه Compose بدون کلید به `/health` جواب می‌دهد.

لپ‌تاپ:
```bash
curl -s -o /dev/null -w '%{http_code}\n' https://aegis.example.ir/api/v1/jobs
curl -s -u demo https://aegis.example.ir/api/v1/audit/verify
```

دستور اول باید `401` بدهد، یعنی بدون رمز بسته است. دومی باید `{"ok": true, ...}` برگرداند.

صفحه اصلی:

لپ‌تاپ:
```bash
curl -s -u demo -o /dev/null -w '%{http_code}\n' https://aegis.example.ir/
```

باید `200` بدهد. `502` یعنی `web` بالا نیست: `docker compose logs web`.

داده دمو را بساز و ببین:

سرور:
```bash
make demo
make demo-status
```

`demo-status` باید برای هر شش مجموعه `demo/normal` و `demo/F1` تا `demo/F5` رخداد نشان دهد و `"audit_chain_ok": true`.

اگر `arvan_gateway` سبز نبود، `detail` آن را بخوان:

- `HTTP 401`: کلید درگاه اشتباه است.
- `HTTP 404`: آدرس درگاه اشتباه است. آیا به `/v1` ختم می‌شود؟
- `ConnectTimeout`: سرور به درگاه آروان راه ندارد.

کلید و آدرس هیچ‌وقت در خروجی سلامت نمی‌آیند.

## ۹. پشتیبان شبانه (`pg_dump`)

`deploy/backup.sh` از دیتابیس `pg_dump` می‌گیرد و در `/var/backups/aegis` نگه می‌دارد. اگر مقصد ابری تنظیم شده باشد، نسخه را به فضای ذخیره‌سازی ابری آروان (S3) هم می‌فرستد. در هر دو جا ۷ روز آخر نگهداری می‌شود.

**۹-۱. فضای ذخیره‌سازی ابری.** در پنل آروان: **فضای ابری ← ساخت سطل (bucket)** با نام `aegis-backups`، خصوصی. از بخش کلیدهای دسترسی یک Access Key و Secret Key بگیر. آدرس endpoint منطقه را هم از همان صفحه بردار، مثلاً `s3.ir-thr-at1.arvanstorage.ir`.

**۹-۲. rclone.** تنظیم تعاملی است تا کلید در تاریخچه shell نماند.

سرور:
```bash
sudo rclone config
```

پاسخ‌ها به ترتیب:

- `n`: remote جدید، با نام `arvan`
- Storage: `s3`
- Provider: `Other`
- `env_auth`: `false`
- Access Key و Secret Key را وارد کن.
- Region را خالی بگذار.
- Endpoint: آدرس منطقه از ۹-۱.
- بقیه گزینه‌ها پیش‌فرض.

سرور:
```bash
sudo rclone lsd arvan:
```

باید `aegis-backups` را نشان دهد.

**۹-۳. اجرای دستی یک بار:**

سرور:
```bash
cd /opt/aegis
sudo AEGIS_BACKUP_REMOTE=arvan:aegis-backups deploy/backup.sh
sudo rclone ls arvan:aegis-backups
```

**۹-۴. cron شبانه.** ساعت ۰۲:۱۷ UTC، یعنی ۰۵:۴۷ تهران:

سرور:
```bash
sudo tee /etc/cron.d/aegis-backup >/dev/null <<'EOF'
17 2 * * * root cd /opt/aegis && AEGIS_BACKUP_REMOTE=arvan:aegis-backups deploy/backup.sh >> /var/log/aegis-backup.log 2>&1
EOF
```

فردا صبح `tail /var/log/aegis-backup.log` را ببین. باید یک خط `backup ok` داشته باشد.

## ۱۰. تمرین بازیابی (یک بار، پیش از دمو)

پشتیبانی که بازیابی نشده، پشتیبان نیست. یک بار پیش از جمعه ۱۸ آذر (فریز کد) این را اجرا کن. داده دمو قابل بازسازی است (`make demo`)، پس ریسکی ندارد.

سرور:
**۱۰-۱. بازیابی روی دیتابیس آزمایشی** (دیتابیس اصلی دست نمی‌خورد):

سرور:
```bash
cd /opt/aegis
f=$(ls -t /var/backups/aegis/aegis-*.dump | head -1)
docker compose exec -T db dropdb -U aegis --if-exists aegis_restore_test
docker compose exec -T db createdb -U aegis aegis_restore_test
docker compose exec -T db pg_restore -U aegis -d aegis_restore_test --no-owner < "$f"
q="select (select count(*) from events), (select count(*) from audit_events), (select version_num from alembic_version)"
docker compose exec -T db psql -U aegis -d aegis -tAc "$q"
docker compose exec -T db psql -U aegis -d aegis_restore_test -tAc "$q"
docker compose exec -T db dropdb -U aegis aegis_restore_test
```

دو خط خروجی باید یکی باشند (تعداد رخداد، تعداد ردیف ممیزی، نسخه مهاجرت).

**۱۰-۲. بازیابی روی دیتابیس اصلی** (وقتی واقعاً لازم شد):

سرور:
```bash
cd /opt/aegis
docker compose stop api worker
f=$(ls -t /var/backups/aegis/aegis-*.dump | head -1)
docker compose exec -T db pg_restore -U aegis -d aegis --clean --if-exists < "$f"
docker compose start api worker
curl -s -u demo https://aegis.example.ir/api/v1/audit/verify
```

خروجی آخر باید `{"ok": true, ...}` باشد.

هر دو دستور بالا در ۱۴۰۵-۰۹-۱۲ روی همان `compose.yaml` امتحان شدند: پشتیبان ۶ مگابایتی با ۲۹۴٬۷۱۱ رخداد دمو، بازیابی حدود ۲ ثانیه، شمارش‌ها یکسان و زنجیره ممیزی سالم.

برای بازیابی از فضای ابری، اول فایل را پایین بیاور: `sudo rclone copy arvan:aegis-backups/<نام فایل> /var/backups/aegis/`.

## ۱۱. کار روزمره

سرور:
```bash
cd /opt/aegis
git pull
make up
```

این همان به‌روزرسانی پس از merge هر PR است. `make up` ایمیج‌ها را دوباره می‌سازد و `migrate` مهاجرت‌های تازه را اجرا می‌کند.

دستورهای مفید:

- `make logs`: لاگ همه سرویس‌ها. لاگ یک سرویس: `docker compose logs -f api`.
- `make backup AEGIS_BACKUP_REMOTE=arvan:aegis-backups`: پشتیبان فوری، مثل cron با `sudo` اجرا می‌شود (پوشه پشتیبان و تنظیم rclone مال root است) و رمز sudo را می‌پرسد.
- `make down`: توقف. volume دیتابیس می‌ماند.
- `make demo`: **کل دیتابیس را پاک می‌کند** و وضعیت اول دمو را می‌سازد: داده مصنوعی seed ۴۲ (normal و F1 تا F5)، بارگذاری در دیتابیس، seederهای WSها، و راه‌اندازی دوباره `api` و `worker`. حدود ۲۰ ثانیه طول می‌کشد. پیش از ضبط ویدیو اجرا کن. اگر داده‌ای ارزش نگه‌داشتن دارد، اول `make backup`.
- `make demo-status`: شمار ردیف‌های هر جدول، رخدادهای هر سناریو و سلامت زنجیره ممیزی.

**هرگز `docker compose down -v` روی سرور نزن.** دیتابیس را پاک می‌کند.

## ۱۲. عیب‌یابی

| نشانه | علت محتمل | چه کنم |
| --- | --- | --- |
| `required variable AEGIS_API_KEY is missing` | `.env` ناقص است | گام ۶ |
| `migrate` با کد غیرصفر تمام شد | خطای مهاجرت یا رمز دیتابیس | `docker compose logs migrate` |
| `pull access denied` یا timeout هنگام `make up` | Docker Hub در دسترس نیست | آینه گام ۴ |
| `pip` در build خطای SSL یا 403 داد | PyPI در دسترس نیست | `PIP_INDEX_URL` در `.env` |
| مرورگر رمز می‌خواهد ولی قبول نمی‌کند | hash بدون تک‌کوتیشن در `.env` | گام ۶، بعد `docker compose up -d caddy` |
| Caddy گواهی نمی‌گیرد | DNS به سرور نمی‌رسد، CDN روشن است، یا ۴۴۳ بسته است | گام‌های ۲ و ۷؛ `docker compose logs caddy` |
| `/api/...` جواب 401 می‌دهد با اینکه رمز درست است | `AEGIS_API_KEY` در Caddy و API یکی نیست | هر دو از همان `.env` می‌خوانند؛ `docker compose up -d` |
| `compose build requires buildx` | `docker-buildx` نصب نیست | `sudo apt-get install -y docker-buildx` (گام ۴) |
| `npm ci` در build رابط خطای شبکه داد | npm در دسترس نیست | `NPM_CONFIG_REGISTRY` در `.env` |
| صفحه اصلی 502 | `web` بالا نیست | `docker compose logs web` |
| health: `db` قرمز | دیتابیس بالا نیست یا مهاجرت اجرا نشده | `docker compose ps`، `docker compose logs db migrate` |
