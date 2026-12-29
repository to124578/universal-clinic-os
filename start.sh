#!/usr/bin/env bash
# Universal Clinic OS - one-step start for Mac / Linux.  Usage:  ./start.sh
set -e
cd "$(dirname "$0")"
say() { printf '\n\033[1m%s\033[0m\n' "$1"; }
if ! command -v docker >/dev/null 2>&1; then
  say "Docker is not installed."
  echo "Install 'Docker Desktop' from https://www.docker.com/products/docker-desktop , open it once, then run ./start.sh again."; exit 1
fi
if ! docker info >/dev/null 2>&1; then say "Docker is installed but not running. Open Docker Desktop, wait until it says 'running', then try again."; exit 1; fi
rnd() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }
if [ ! -f .env ]; then
  say "First run: creating your private settings (.env) with random secrets..."
  cat > .env <<EOT
WEB_URL=http://localhost:3000
API_URL=http://localhost:8000
DB_ADMIN_PASSWORD=$(rnd 32)
APP_DB_PASSWORD=$(rnd 32)
JWT_SECRET=$(rnd 48)
WEBHOOK_SECRET=$(rnd 48)
CRON_SECRET=$(rnd 48)
GATEWAY_MODE=test
TRUST_PROXY=0
# Trial mode (demo accounts + test payments). For real use set all three to 0 and fill ADMIN_EMAIL / ADMIN_PASSWORD.
SEED_DEMO=1
ALLOW_DEMO_SEED=1
ALLOW_TEST_GATEWAY=1
EOT
  chmod 600 .env
fi
say "Building and starting (the first time takes 3-6 minutes)..."
docker compose up --build -d
say "Waiting for the app to be ready..."
for i in $(seq 1 60); do curl -fs http://localhost:8000/api/health >/dev/null 2>&1 && break; sleep 3; done
curl -fs http://localhost:8000/api/health >/dev/null 2>&1 || { echo "Not ready. Run: docker compose logs api"; exit 1; }
say "READY!  Open http://localhost:3000"
echo "Demo password for every demo account: demo-pass-123"
echo "  Reception: desk@sunrise.dev   Doctor: doctor@sunrise.dev   Clinic owner: owner@sunrise.dev"
echo "  Patient: patient@demo.dev     Platform reviewer: reviewer@demo.dev"
echo "To stop: ./stop.sh      To back up the database: ./backup.sh"
