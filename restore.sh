#!/usr/bin/env bash
# Restores a backup:  ./restore.sh backups/clinic-YYYYMMDD-HHMMSS.sql.gz   (this REPLACES the current data)
cd "$(dirname "$0")"
[ -f "$1" ] || { echo "Usage: ./restore.sh <backup file from the backups folder>"; exit 1; }
read -r -p "This replaces ALL current data with $1. Type YES to continue: " a; [ "$a" = "YES" ] || { echo "Cancelled."; exit 1; }
docker compose stop api web >/dev/null
docker compose exec -T db psql -U postgres -d postgres -c "DROP DATABASE IF EXISTS clinic WITH (FORCE)" -c "CREATE DATABASE clinic" >/dev/null
gunzip -c "$1" | docker compose exec -T db psql -U postgres -d clinic -q -v ON_ERROR_STOP=1 >/dev/null && echo "Restored." || { echo "Restore FAILED"; exit 1; }
docker compose up -d api web
