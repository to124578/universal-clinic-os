#!/usr/bin/env bash
# Recreates the demo database from scratch (schema + demo data). Usage: scripts/reset_demo_db.sh [admin-url]
set -e
ADMIN=${1:-postgresql://postgres@127.0.0.1:5433/postgres}
URL=${DATABASE_URL:-postgresql://postgres@127.0.0.1:5433/clinic}
psql "$ADMIN" -qc "DROP DATABASE IF EXISTS clinic WITH (FORCE)" -c "CREATE DATABASE clinic"
cd "$(dirname "$0")/../backend"
DATABASE_URL=$URL python3 -m app.cli initdb
DATABASE_URL=$URL python3 -m app.cli seed
