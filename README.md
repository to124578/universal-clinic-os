# Universal Clinic OS

A configurable clinic platform: patients book online and get a **token + arrival window**; reception runs a **live queue with ETA**; doctors consult and write **digital prescriptions**; billing with **UPI QR and printable bills**; WhatsApp/SMS-style notifications; clinic and doctor verification. One system serves many clinics, and each clinic is kept apart by the database itself.

Built by Tushar Ojha (Roll No. 24030091), B.Tech CSE, Quantum University. Python (FastAPI) + PostgreSQL + Next.js.

> **Demo software.** All sample data is invented. Payments run in **test mode** (no real money). Before using it with real patients you need legal review (health-data/privacy law, medical-records rules) and a real payment provider agreement.

---

## 1. Easiest way to start (no programming knowledge needed)

You only need to install **one** program: **Docker Desktop** (free) — https://www.docker.com/products/docker-desktop
Install it, open it once, and wait until it says it is running.

| Your computer | What to do |
|---|---|
| **Windows** | Open the project folder and **double-click `start.bat`** |
| **Mac / Linux** | Open Terminal in the project folder and run `./start.sh` |

The first start takes 3–6 minutes (it downloads and builds everything). When it says **READY**, open **http://localhost:3000** in your browser.

To stop: double-click `stop.bat` (Windows) or run `./stop.sh`. Your data is kept. Start again any time with the same start file.

### Demo accounts (password for all: `demo-pass-123`)
| Who | Email | What you can try |
|---|---|---|
| Patient | `patient@demo.dev` | book a visit, see token & ETA, pay a bill, see prescriptions |
| Reception | `desk@sunrise.dev` | queue, check-in, walk-ins, bills, record payment, messages |
| Doctor | `doctor@sunrise.dev` | call next patient, consultation, prescription |
| Clinic owner | `owner@sunrise.dev` | clinic setup, doctors & timings, staff, audit log |
| Platform reviewer | `reviewer@demo.dev` | verify / reject clinics and doctors |
| Second clinic type | `desk@flexcare.dev`, `doctor@flexcare.dev`, `owner@flexcare.dev` | Physiotherapy template — same software, different settings |

A good first tour: sign in as the **patient** → book a visit → sign in as **reception** (use a private window) → check the patient in → sign in as **doctor** → *Call next* → finish → back at reception create the bill and record payment → patient sees the bill and prescription.

The **waiting-room screen** (button on the reception page) shows tokens only, never names — put it on a TV.

### Something went wrong?
| Problem | Fix |
|---|---|
| "Docker is not running" | Open Docker Desktop and wait for "running" |
| Page does not open | Wait 1 minute after READY; use `http://localhost:3000` (not https) |
| Port already in use | Close the other program using port 3000 or 8000, or restart the computer |
| Want to see what failed | `docker compose logs api` |
| Start completely fresh (**deletes all data**) | `docker compose down -v` then start again |

---

## 2. What is included

```
backend/    Python API (FastAPI), database schema (db/schema.sql), 50 automated tests
  data/     SYNTHETIC datasets: 40 sample patients, fee lists per clinic type
frontend/   Next.js web app (phone, tablet, laptop; dark mode; installable)
scripts/    reset_demo_db.sh, e2e_browser.py (full browser test)
start.* stop.* backup.sh   one-click helpers
docker-compose.yml         database + API + web + scheduler
```

**Datasets.** `backend/data/patients_sample.csv`, `fees_general_opd.csv`, `fees_physiotherapy.csv` are loaded automatically on first start, together with two verified demo clinics, doctors with Mon–Sat schedules, and staff. They are invented. Set `SEED_DEMO=0` in `.env` to skip all demo data for a clean install (add `ADMIN_EMAIL=you@x.com` and `ADMIN_PASSWORD=<strong password>` to create your own platform reviewer account).

**Works on:** current and roughly the last 5 years of Chrome, Edge, Firefox, Safari (iOS 12+), Android 5+ browsers, on phones, tablets and computers. The layout adapts automatically. *No software can honestly promise every old version ever made*; very old browsers may show a plain but usable layout or not work.

---

## 3. Security — what protects the system

| Layer | Protection |
|---|---|
| **Data isolation** | PostgreSQL row-level security: every request runs as a restricted database role bound to the signed-in user's clinic. Even a bug in the app code cannot show one clinic's data to another. Tested at database and API level. |
| **Least privilege** | The web app logs in to the database as `clinic_app` — not a superuser, no table rights of its own. Reception/doctor/patient/reviewer roles each see only what they need (reviewers never see patient data). |
| **Passwords & sessions** | scrypt hashing with per-user salt; signed tokens that expire (12 h); forged / unsigned / expired tokens rejected (tested); passwords need 8+ chars with letters and numbers, common ones refused. |
| **Brute-force defence** | 5 wrong passwords lock that account for 15 minutes (the lock is stored in the database, so it holds even with several API copies behind a load balancer); sign-in rate limit per address; global request rate limit; request size cap. Same message for "unknown email" and "wrong password". |
| **Payments** | Signed webhooks (HMAC), amount check, replay/duplicate protection. No card data is ever stored. Paid bills cannot be edited (database trigger); refunds are separate reversing entries; owner only. |
| **Audit** | Append-only audit log (cannot be edited or deleted, even by the app). |
| **Web headers** | Strict Content-Security-Policy, no framing (clickjacking), no MIME sniffing, HSTS, no referrer leakage, API responses never cached. |
| **Network** | In Docker the database has **no public port**; containers run read-only, without extra Linux privileges. API/web are bound to your own computer only (`127.0.0.1`). |
| **Safe by default** | In production mode the API **refuses to start** with weak/default secrets, `*` CORS, or an unconfirmed test payment gateway, or demo accounts. API docs are switched off. Secrets are generated randomly on first start into `.env` (never commit it). |
| **Privacy by design** | Messages never contain clinical details; the waiting-room screen shows tokens only; registration numbers stored masked; patient consent captured at booking. |

### Be realistic
No system can be promised "unhackable". This one is built defensively and tested, but you must also: keep `.env` private; **delete or change the demo accounts before real use** (production defaults already have `SEED_DEMO=0`; only `start.sh`/`start.bat` turn the demo on, for a private trial); use HTTPS when it is on the internet (see §5); keep Docker and your computer updated; take backups (`backup.sh`); and get an independent security review before real patient data.

---

## 4. Testing

```bash
cd backend
pip install -r requirements.txt
python3 -m pytest tests -q          # needs PostgreSQL; set TEST_DATABASE_URL (default postgresql://postgres@127.0.0.1:5433/clinic_test)
```
52 tests cover: ETA maths, token allocation, double-booking races (40 simultaneous attempts), cancellation + waitlist promotion, both clinic templates, verification, queue flow, messages, billing/payments/webhooks/refunds, tenant isolation, role limits, lockout, rate limits, headers, forged tokens, production-config checks.

Full browser test (phone, tablet, laptop sizes; checks for console/CSP errors): `python3 scripts/e2e_browser.py ./shots` with the app running (needs `pip install playwright && playwright install chromium`).

---

## 5. Putting it on the internet (free-plan route)

1. **Database:** Supabase free project → run `backend/db/schema.sql` in its SQL editor. Use a non-superuser login for `DATABASE_URL` (see `python -m app.cli initdb` with `APP_DB_PASSWORD`).
2. **API:** Render free web service, root `backend`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers`. Env: `APP_ENV=production`, `DATABASE_URL`, `JWT_SECRET`, `WEBHOOK_SECRET`, `CRON_SECRET` (each 32+ random chars), `CORS_ORIGINS=https://your-site`, `TRUST_PROXY=1`, `ALLOW_TEST_GATEWAY=1`. (Free Render sleeps after 15 min idle.)
3. **Web:** Vercel (Hobby), root `frontend`, env `NEXT_PUBLIC_API_URL=https://your-api`. Both give you HTTPS automatically.
4. **Scheduler:** a GitHub Actions / Supabase cron job every 5 min: `curl -X POST -H "X-Cron-Secret: …" https://your-api/api/jobs/tick`.
5. **Backups:** free database plans may not back up for you. With Docker, a `backup` service saves a compressed copy every day (keeps the newest 14) into `./backups`; `./backup.sh` makes one on demand (`BACKUP_COPY_DIR=/other/drive` also copies it elsewhere) and `./restore.sh <file>` restores it. A restore drill (dump, restore into an empty database, compare row counts) was run and matched. On a hosted database, also use its own backups / point-in-time recovery if your plan has them. There is no live standby copy: a standby needs a managed database (paid tiers on Supabase / AWS RDS).

Real WhatsApp needs a Meta-approved template and patient opt-in (`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_ID`). Real payments need a gateway account in live mode and a different `GATEWAY_MODE`; this build only includes the test gateway.

### Using it from other devices on your Wi-Fi
Edit `.env`: set `WEB_URL=http://<your-computer-ip>:3000` and `API_URL=http://<your-computer-ip>:8000`, change the two `ports` lines in `docker-compose.yml` from `127.0.0.1:…` to `0.0.0.0:…`, then `docker compose up --build -d`. Only do this on a network you trust.

## 6. Running without Docker (developers)
PostgreSQL 13+ → `createdb clinic` → `cd backend && pip install -r requirements.txt && python -m app.cli initdb && python -m app.cli seed && uvicorn app.main:app --port 8000` → `cd frontend && npm install && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev`.

## 7. Known limits
- Docker packaging was written carefully but could not be run in the build sandbox here; the app, tests and browser test were run directly. If `start` fails, send me `docker compose logs`.
- The per-address request limiter is per server process; with several API copies, add the host's firewall/load-balancer limit. Sign-in lockout is shared through the database.
- Test payment gateway only; UPI QR is a standard `upi://` link for the clinic's own UPI ID.
- Retention periods, consent wording and notification templates need legal review for your state/country.
