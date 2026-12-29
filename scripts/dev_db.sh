#!/usr/bin/env bash
# Starts a local PostgreSQL for development (Linux). Usage: scripts/dev_db.sh
set -e
PGBIN=${PGBIN:-/usr/lib/postgresql/16/bin}; DATA=${PGDATA:-/tmp/pgdata}; PORT=${PGPORT:-5433}
if [ ! -d "$DATA" ]; then $PGBIN/initdb -D "$DATA" -A trust >/dev/null; fi
$PGBIN/pg_ctl -D "$DATA" -o "-p $PORT -k /tmp" -l /tmp/pg.log start || true
echo "postgresql://postgres@127.0.0.1:$PORT/clinic"
