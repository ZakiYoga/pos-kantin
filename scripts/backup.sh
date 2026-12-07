#!/usr/bin/env bash
# Cadangan database (pg_dump) dan file tanda tangan. Jalankan dari server, mis. lewat cron.
set -euo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

dump_to() {  # dump_to <berkas> <perintah...>: tulis ke berkas sementara, pindahkan hanya jika sukses dan tidak kosong
  local target="$1"; shift
  if "$@" > "$target.tmp" && [ -s "$target.tmp" ]; then
    mv "$target.tmp" "$target"
  else
    rm -f "$target.tmp"
    echo "GAGAL membuat $target" >&2
    return 1
  fi
}

dump_to "$BACKUP_DIR/db_$STAMP.sql.gz" \
  bash -c 'docker compose exec -T db sh -c '\''pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"'\'' | gzip'
dump_to "$BACKUP_DIR/media_$STAMP.tar.gz" \
  docker compose exec -T backend tar czf - -C /app media

# Hapus cadangan yang lebih lama dari KEEP_DAYS hari
find "$BACKUP_DIR" -type f \( -name 'db_*.sql.gz' -o -name 'media_*.tar.gz' \) -mtime +"$KEEP_DAYS" -delete

echo "$(date '+%F %T') OK db_$STAMP.sql.gz media_$STAMP.tar.gz"
