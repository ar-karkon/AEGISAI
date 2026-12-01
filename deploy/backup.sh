#!/usr/bin/env bash
# Nightly Postgres backup (docs/DEPLOY.md, step 9). Owner: WS3.
# pg_dump (custom format) -> $AEGIS_BACKUP_DIR, then optionally -> Arvan Object Storage with rclone.
# Keeps $AEGIS_BACKUP_KEEP_DAYS days (default 7) in both places. Run from anywhere; exits non-zero on failure.
set -euo pipefail
cd "$(dirname "$0")/.."

DIR=${AEGIS_BACKUP_DIR:-/var/backups/aegis}
REMOTE=${AEGIS_BACKUP_REMOTE:-}          # e.g. "arvan:aegis-backups"; empty = local copy only
KEEP_DAYS=${AEGIS_BACKUP_KEEP_DAYS:-7}

mkdir -p "$DIR"
f="$DIR/aegis-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db pg_dump -U aegis -d aegis -Fc > "$f.part"
test -s "$f.part" || { echo "backup FAILED: empty dump" >&2; rm -f "$f.part"; exit 1; }
mv "$f.part" "$f"
find "$DIR" -name 'aegis-*.dump' -mtime +"$((KEEP_DAYS - 1))" -delete

if [ -n "$REMOTE" ]; then
  rclone copy "$f" "$REMOTE/"
  rclone delete --min-age "${KEEP_DAYS}d" --include 'aegis-*.dump' "$REMOTE/"
fi
echo "$(date -u +%FT%TZ) backup ok: $f ($(du -h "$f" | cut -f1))${REMOTE:+ -> $REMOTE}"
