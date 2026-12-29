#!/usr/bin/env bash
# Saves a compressed copy of the whole database into ./backups and keeps the newest 14 (BACKUP_KEEP).
# Set BACKUP_COPY_DIR=/path/to/another/drive to also copy it off this computer. (docker-compose also makes one automatically every day.)
cd "$(dirname "$0")"; mkdir -p backups
f="backups/clinic-$(date +%Y%m%d-%H%M%S).sql.gz"
docker compose exec -T db pg_dump -U postgres clinic | gzip > "$f" && chmod 600 "$f" || { rm -f "$f"; echo "Backup FAILED"; exit 1; }
gzip -t "$f" && [ "$(wc -c <"$f")" -gt 1000 ] || { echo "Backup file looks broken: $f"; exit 1; }
echo "Backup saved: $f"
ls -1t backups/clinic-*.sql.gz 2>/dev/null | tail -n +$(( ${BACKUP_KEEP:-14} + 1 )) | xargs -r rm -f
[ -n "$BACKUP_COPY_DIR" ] && mkdir -p "$BACKUP_COPY_DIR" && cp "$f" "$BACKUP_COPY_DIR"/ && echo "Also copied to $BACKUP_COPY_DIR"
exit 0
