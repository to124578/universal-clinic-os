-- Universal Clinic OS: PostgreSQL schema with row-level security (RLS).
-- Works on plain PostgreSQL 13+ and on Supabase. Run as the owner role (e.g. postgres).
-- The API connects as the owner but, inside every transaction, does SET LOCAL ROLE
-- to one of three restricted roles, so RLS is always enforced:
--   app_user : tenant data, claims come from set_config('app.*')
--   app_auth : only sign-in / sign-up (users, clinics)
--   app_jobs : only lists verified clinics for the scheduler

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN CREATE ROLE app_user NOLOGIN NOBYPASSRLS; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_auth') THEN CREATE ROLE app_auth NOLOGIN NOBYPASSRLS; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_jobs') THEN CREATE ROLE app_jobs NOLOGIN NOBYPASSRLS; END IF;
END $$;
GRANT app_user, app_auth, app_jobs TO CURRENT_USER;

-- ---------- claim helpers (set per transaction by the API) ----------
CREATE OR REPLACE FUNCTION app_user() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION app_clinic() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.clinic_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION app_role() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT coalesce(nullif(current_setting('app.role', true), ''), 'anon') $$;
-- 'system' is the server acting for one clinic after a verified webhook or scheduler tick
CREATE OR REPLACE FUNCTION is_staff() RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT app_role() IN ('owner', 'receptionist', 'doctor', 'system') $$;

-- ---------- tables ----------
CREATE TABLE IF NOT EXISTS clinics (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  slug text NOT NULL UNIQUE,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','submitted','under_review','verified','rejected','suspended')),
  template_key text NOT NULL,
  config jsonb NOT NULL DEFAULT '{}',          -- only this clinic's overrides on top of the template
  config_version int NOT NULL DEFAULT 1,
  city text, address text, phone text,
  upi_vpa text,                                 -- clinic's UPI address for the reception QR
  reg_ref_masked text,                          -- masked registration reference, never the document
  owner_id uuid,
  review_note text,
  created_at timestamptz NOT NULL DEFAULT now(),
  verified_at timestamptz
);

CREATE TABLE IF NOT EXISTS users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid REFERENCES clinics(id) ON DELETE CASCADE,
  role text NOT NULL CHECK (role IN ('patient','receptionist','doctor','owner','reviewer')),
  email text NOT NULL,
  phone text,
  password_hash text NOT NULL,
  full_name text NOT NULL,
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (lower(email));

CREATE TABLE IF NOT EXISTS doctors (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  name text NOT NULL,
  specialty text,
  council text,
  reg_no_masked text,
  verification text NOT NULL DEFAULT 'pending' CHECK (verification IN ('pending','verified','rejected')),
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_doctors_clinic ON doctors (clinic_id);

CREATE TABLE IF NOT EXISTS doctor_schedules (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  doctor_id uuid NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
  weekday int NOT NULL CHECK (weekday BETWEEN 0 AND 6),   -- 0 = Monday
  start_time time NOT NULL,
  end_time time NOT NULL CHECK (end_time > start_time)
);
CREATE INDEX IF NOT EXISTS ix_sched_doctor ON doctor_schedules (doctor_id, weekday);

CREATE TABLE IF NOT EXISTS patients (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  name text NOT NULL,
  phone text,
  gender text,
  birth_year int,
  consent_at timestamptz,
  is_sandbox boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_patient_user ON patients (clinic_id, user_id) WHERE user_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_patients_phone ON patients (clinic_id, phone);

CREATE TABLE IF NOT EXISTS counters (
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  scope text NOT NULL,
  value int NOT NULL DEFAULT 0,
  PRIMARY KEY (clinic_id, scope)
);

CREATE TABLE IF NOT EXISTS appointments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  doctor_id uuid NOT NULL REFERENCES doctors(id),
  patient_id uuid NOT NULL REFERENCES patients(id),
  day date NOT NULL,
  slot_start time,                                  -- null for walk-ins
  kind text NOT NULL DEFAULT 'booked' CHECK (kind IN ('booked','walkin')),
  visit_type text NOT NULL,
  token text NOT NULL,
  token_seq int NOT NULL,
  status text NOT NULL DEFAULT 'booked' CHECK (status IN ('booked','checked_in','in_consult','done','cancelled','no_show')),
  token_void boolean NOT NULL DEFAULT false,         -- cancelled tokens are voided, never reused or renumbered
  priority int NOT NULL DEFAULT 0,
  priority_reason text,
  eta timestamptz,
  window_start timestamptz,
  window_end timestamptz,
  ahead int,
  last_notified_eta timestamptz,
  alerts_sent jsonb NOT NULL DEFAULT '[]',
  on_my_way boolean NOT NULL DEFAULT false,
  source text NOT NULL DEFAULT 'online',
  created_at timestamptz NOT NULL DEFAULT now(),
  checked_in_at timestamptz,
  started_at timestamptz,
  ended_at timestamptz,
  cancelled_at timestamptz,
  cancel_reason text,
  UNIQUE (doctor_id, day, token)
);
-- one active booking per slot: this is what stops double booking under concurrency
CREATE UNIQUE INDEX IF NOT EXISTS uq_slot ON appointments (doctor_id, day, slot_start)
  WHERE slot_start IS NOT NULL AND status <> 'cancelled';
CREATE INDEX IF NOT EXISTS ix_appt_queue ON appointments (clinic_id, doctor_id, day, status);
CREATE INDEX IF NOT EXISTS ix_appt_patient ON appointments (patient_id, day DESC);

CREATE TABLE IF NOT EXISTS waitlist (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  doctor_id uuid NOT NULL REFERENCES doctors(id),
  patient_id uuid NOT NULL REFERENCES patients(id),
  day date NOT NULL,
  visit_type text NOT NULL,
  status text NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting','promoted','expired')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_wait ON waitlist (doctor_id, day, status, created_at);

CREATE TABLE IF NOT EXISTS encounters (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  appointment_id uuid NOT NULL UNIQUE REFERENCES appointments(id),
  doctor_id uuid NOT NULL REFERENCES doctors(id),
  patient_id uuid NOT NULL REFERENCES patients(id),
  data jsonb NOT NULL DEFAULT '{}',                  -- fields come from the clinic template
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS prescriptions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  encounter_id uuid NOT NULL REFERENCES encounters(id),
  patient_id uuid NOT NULL REFERENCES patients(id),
  doc_type text NOT NULL,
  items jsonb NOT NULL DEFAULT '[]',
  notes text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_rx_patient ON prescriptions (patient_id, created_at DESC);

CREATE TABLE IF NOT EXISTS invoices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  appointment_id uuid REFERENCES appointments(id),
  patient_id uuid NOT NULL REFERENCES patients(id),
  number text NOT NULL,
  items jsonb NOT NULL,
  total numeric(12,2) NOT NULL CHECK (total >= 0),
  status text NOT NULL DEFAULT 'unpaid' CHECK (status IN ('unpaid','paid','void')),
  receipt_no text,
  created_by uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  paid_at timestamptz,
  UNIQUE (clinic_id, number)
);
CREATE INDEX IF NOT EXISTS ix_inv_patient ON invoices (patient_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_inv_clinic ON invoices (clinic_id, created_at DESC);

CREATE TABLE IF NOT EXISTS payments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  invoice_id uuid NOT NULL REFERENCES invoices(id),
  kind text NOT NULL DEFAULT 'payment' CHECK (kind IN ('payment','refund')),
  method text NOT NULL CHECK (method IN ('upi_qr','gateway','cash','card')),
  amount numeric(12,2) NOT NULL CHECK (amount > 0),
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','succeeded','failed')),
  provider_ref text,
  raw jsonb,
  recorded_by uuid,
  created_at timestamptz NOT NULL DEFAULT now()
);
-- a repeated gateway confirmation can never create a second payment
CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_ref ON payments (provider_ref) WHERE provider_ref IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_pay_invoice ON payments (invoice_id);

CREATE TABLE IF NOT EXISTS notifications (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  clinic_id uuid NOT NULL REFERENCES clinics(id) ON DELETE CASCADE,
  appointment_id uuid,
  patient_id uuid,
  channel text NOT NULL DEFAULT 'whatsapp',
  to_phone text,
  kind text NOT NULL,
  body text NOT NULL,                                -- never contains clinical details
  status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','failed','suppressed')),
  created_at timestamptz NOT NULL DEFAULT now(),
  sent_at timestamptz,
  error text
);
CREATE INDEX IF NOT EXISTS ix_notif_queue ON notifications (clinic_id, status, created_at);

CREATE TABLE IF NOT EXISTS audit_log (
  id bigserial PRIMARY KEY,
  clinic_id uuid,
  actor_id uuid,
  actor_role text,
  action text NOT NULL,
  entity text,
  entity_id text,
  meta jsonb,
  at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_audit_clinic ON audit_log (clinic_id, at DESC);

-- ---------- paid invoices are never edited ----------
CREATE OR REPLACE FUNCTION invoice_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'invoices cannot be deleted'; END IF;
  IF OLD.status = 'paid' AND (NEW.items IS DISTINCT FROM OLD.items OR NEW.total IS DISTINCT FROM OLD.total
       OR NEW.number IS DISTINCT FROM OLD.number OR NEW.patient_id IS DISTINCT FROM OLD.patient_id
       OR NEW.status NOT IN ('paid')) THEN
    RAISE EXCEPTION 'paid invoices are immutable; issue a refund entry instead';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_invoice_guard ON invoices;
CREATE TRIGGER trg_invoice_guard BEFORE UPDATE OR DELETE ON invoices FOR EACH ROW EXECUTE FUNCTION invoice_guard();

CREATE OR REPLACE FUNCTION immutable_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
DROP TRIGGER IF EXISTS trg_audit_ro ON audit_log;
CREATE TRIGGER trg_audit_ro BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION immutable_guard();

-- ---------- grants ----------
GRANT USAGE ON SCHEMA public TO app_user, app_auth, app_jobs;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO app_user, app_auth, app_jobs;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_user;
REVOKE UPDATE, DELETE ON audit_log FROM app_user;
REVOKE DELETE ON invoices, payments, appointments FROM app_user;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app_user;
GRANT SELECT, INSERT ON users TO app_auth;
GRANT SELECT, INSERT, UPDATE ON clinics TO app_auth;
GRANT SELECT ON clinics TO app_jobs;

-- ---------- row-level security ----------
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['clinics','users','doctors','doctor_schedules','patients','counters','appointments',
    'waitlist','encounters','prescriptions','invoices','payments','notifications','audit_log'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;

-- helper: drop & create so the file can be re-run
DO $$ DECLARE r record; BEGIN
  FOR r IN SELECT policyname, tablename FROM pg_policies WHERE schemaname = 'public' LOOP
    EXECUTE format('DROP POLICY %I ON %I', r.policyname, r.tablename);
  END LOOP;
END $$;

-- clinics: public directory shows verified clinics only
CREATE POLICY clinics_read ON clinics FOR SELECT TO app_user
  USING (status = 'verified' OR id = app_clinic() OR app_role() = 'reviewer');
CREATE POLICY clinics_owner_write ON clinics FOR UPDATE TO app_user
  USING (id = app_clinic() AND app_role() = 'owner') WITH CHECK (id = app_clinic() AND app_role() = 'owner');
CREATE POLICY clinics_reviewer_write ON clinics FOR UPDATE TO app_user
  USING (app_role() = 'reviewer') WITH CHECK (app_role() = 'reviewer');
CREATE POLICY clinics_auth ON clinics FOR ALL TO app_auth USING (true) WITH CHECK (true);
CREATE POLICY clinics_jobs ON clinics FOR SELECT TO app_jobs USING (status = 'verified');

-- users
CREATE POLICY users_self ON users FOR SELECT TO app_user USING (id = app_user());
CREATE POLICY users_owner_read ON users FOR SELECT TO app_user USING (app_role() = 'owner' AND clinic_id = app_clinic());
CREATE POLICY users_owner_add ON users FOR INSERT TO app_user
  WITH CHECK (app_role() = 'owner' AND clinic_id = app_clinic() AND role IN ('receptionist','doctor'));
CREATE POLICY users_auth ON users FOR ALL TO app_auth USING (true) WITH CHECK (true);

-- doctors and schedules: readable by everyone once the clinic is verified
CREATE POLICY doctors_public ON doctors FOR SELECT TO app_user
  USING (active AND verification = 'verified' AND EXISTS (SELECT 1 FROM clinics c WHERE c.id = clinic_id AND c.status = 'verified'));
CREATE POLICY doctors_staff ON doctors FOR ALL TO app_user
  USING (clinic_id = app_clinic() AND is_staff()) WITH CHECK (clinic_id = app_clinic() AND is_staff());
CREATE POLICY doctors_reviewer ON doctors FOR SELECT TO app_user USING (app_role() = 'reviewer');
CREATE POLICY doctors_reviewer_upd ON doctors FOR UPDATE TO app_user USING (app_role() = 'reviewer') WITH CHECK (app_role() = 'reviewer');
CREATE POLICY sched_public ON doctor_schedules FOR SELECT TO app_user
  USING (EXISTS (SELECT 1 FROM clinics c WHERE c.id = clinic_id AND c.status = 'verified'));
CREATE POLICY sched_staff ON doctor_schedules FOR ALL TO app_user
  USING (clinic_id = app_clinic() AND is_staff()) WITH CHECK (clinic_id = app_clinic() AND is_staff());

-- generic staff access for tenant tables
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['patients','counters','appointments','waitlist','encounters','prescriptions','invoices','payments','notifications'] LOOP
    EXECUTE format('CREATE POLICY %I ON %I FOR ALL TO app_user USING (clinic_id = app_clinic() AND is_staff()) WITH CHECK (clinic_id = app_clinic() AND is_staff())', t || '_staff', t);
  END LOOP;
END $$;

-- patients: a signed-in patient sees and creates only their own profile in the clinic they pick
CREATE POLICY patients_self ON patients FOR SELECT TO app_user USING (user_id = app_user());
CREATE POLICY patients_self_ins ON patients FOR INSERT TO app_user
  WITH CHECK (app_role() = 'patient' AND user_id = app_user() AND clinic_id = app_clinic());
CREATE POLICY patients_self_upd ON patients FOR UPDATE TO app_user USING (user_id = app_user()) WITH CHECK (user_id = app_user());

CREATE POLICY appt_patient_read ON appointments FOR SELECT TO app_user
  USING (patient_id IN (SELECT id FROM patients WHERE user_id = app_user()));
CREATE POLICY appt_patient_ins ON appointments FOR INSERT TO app_user
  WITH CHECK (app_role() = 'patient' AND clinic_id = app_clinic() AND source = 'online'
              AND patient_id IN (SELECT id FROM patients WHERE user_id = app_user()));
CREATE POLICY appt_patient_upd ON appointments FOR UPDATE TO app_user
  USING (app_role() = 'patient' AND patient_id IN (SELECT id FROM patients WHERE user_id = app_user()))
  WITH CHECK (app_role() = 'patient' AND patient_id IN (SELECT id FROM patients WHERE user_id = app_user()));
-- the board of a doctor-day is needed to compute queue position; patients see it through the API only (no direct policy)

CREATE POLICY counters_patient ON counters FOR ALL TO app_user
  USING (app_role() = 'patient' AND clinic_id = app_clinic() AND scope LIKE 'token:%')
  WITH CHECK (app_role() = 'patient' AND clinic_id = app_clinic() AND scope LIKE 'token:%');
CREATE POLICY wait_patient ON waitlist FOR ALL TO app_user
  USING (patient_id IN (SELECT id FROM patients WHERE user_id = app_user()))
  WITH CHECK (clinic_id = app_clinic() AND patient_id IN (SELECT id FROM patients WHERE user_id = app_user()));
CREATE POLICY rx_patient ON prescriptions FOR SELECT TO app_user
  USING (patient_id IN (SELECT id FROM patients WHERE user_id = app_user()));
CREATE POLICY inv_patient ON invoices FOR SELECT TO app_user
  USING (patient_id IN (SELECT id FROM patients WHERE user_id = app_user()));
CREATE POLICY pay_patient_read ON payments FOR SELECT TO app_user
  USING (invoice_id IN (SELECT id FROM invoices WHERE patient_id IN (SELECT id FROM patients WHERE user_id = app_user())));
CREATE POLICY pay_patient_ins ON payments FOR INSERT TO app_user
  WITH CHECK (app_role() = 'patient' AND clinic_id = app_clinic() AND status = 'pending' AND method = 'gateway' AND kind = 'payment'
              AND invoice_id IN (SELECT id FROM invoices WHERE patient_id IN (SELECT id FROM patients WHERE user_id = app_user())));
CREATE POLICY notif_patient_ins ON notifications FOR INSERT TO app_user
  WITH CHECK (app_role() = 'patient' AND clinic_id = app_clinic());

-- audit log: anyone may append inside their own clinic scope, only the clinic owner reads it
CREATE POLICY audit_ins ON audit_log FOR INSERT TO app_user WITH CHECK (clinic_id IS NULL OR clinic_id = app_clinic() OR app_role() = 'reviewer');
CREATE POLICY audit_owner ON audit_log FOR SELECT TO app_user USING (clinic_id = app_clinic() AND app_role() = 'owner');

-- ---------- narrow public helpers (SECURITY DEFINER: they bypass RLS, so each exposes only what is safe) ----------
CREATE OR REPLACE FUNCTION taken_slots(p_doctor uuid, p_day date) RETURNS SETOF time
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT slot_start FROM appointments
  WHERE doctor_id = p_doctor AND day = p_day AND slot_start IS NOT NULL AND status <> 'cancelled'
$$;

-- waiting-room board: tokens only, no names, only verified clinics
CREATE OR REPLACE FUNCTION public_board(p_clinic uuid, p_day date)
RETURNS TABLE (doctor_id uuid, doctor_name text, token text, status text, ahead int)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT a.doctor_id, d.name, a.token, a.status, a.ahead
  FROM appointments a JOIN doctors d ON d.id = a.doctor_id JOIN clinics c ON c.id = a.clinic_id
  WHERE a.clinic_id = p_clinic AND a.day = p_day AND c.status = 'verified'
    AND a.status IN ('in_consult', 'checked_in')
  ORDER BY d.name, (a.status = 'in_consult') DESC, a.ahead NULLS LAST, a.token
$$;
GRANT EXECUTE ON FUNCTION taken_slots(uuid, date), public_board(uuid, date) TO app_user;

-- ---------- shared sign-in lockout (works with several API copies behind a load balancer) ----------
CREATE TABLE IF NOT EXISTS login_throttle (
  email text PRIMARY KEY,
  fails int NOT NULL DEFAULT 0,
  window_start timestamptz NOT NULL DEFAULT now(),
  locked_until timestamptz
);
ALTER TABLE login_throttle ENABLE ROW LEVEL SECURITY;
ALTER TABLE login_throttle FORCE ROW LEVEL SECURITY;
REVOKE ALL ON login_throttle FROM app_user, app_jobs, PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON login_throttle TO app_auth;
DROP POLICY IF EXISTS throttle_auth ON login_throttle;
CREATE POLICY throttle_auth ON login_throttle FOR ALL TO app_auth USING (true) WITH CHECK (true);

-- ---------------------------------------------------------------------------
-- Upgrade v2: contact messages and password resets
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS contact_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  email text NOT NULL,
  topic text NOT NULL DEFAULT 'general',
  message text NOT NULL,
  handled boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE contact_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE contact_messages FORCE ROW LEVEL SECURITY;
REVOKE ALL ON contact_messages FROM app_user, app_auth, app_jobs, PUBLIC;
GRANT INSERT ON contact_messages TO app_auth;
GRANT SELECT, UPDATE ON contact_messages TO app_user;
DROP POLICY IF EXISTS contact_insert ON contact_messages;
CREATE POLICY contact_insert ON contact_messages FOR INSERT TO app_auth WITH CHECK (true);
DROP POLICY IF EXISTS contact_reviewer_read ON contact_messages;
CREATE POLICY contact_reviewer_read ON contact_messages FOR SELECT TO app_user USING (app_role() = 'reviewer');
DROP POLICY IF EXISTS contact_reviewer_upd ON contact_messages;
CREATE POLICY contact_reviewer_upd ON contact_messages FOR UPDATE TO app_user USING (app_role() = 'reviewer') WITH CHECK (app_role() = 'reviewer');

-- A reset request stores only a hash of the one-time token. Reviewers can issue a link for staff accounts (never patients).
CREATE TABLE IF NOT EXISTS password_resets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  email text NOT NULL,
  user_role text NOT NULL,
  token_hash text,
  status text NOT NULL DEFAULT 'requested' CHECK (status IN ('requested','issued','used','expired')),
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_password_resets_token ON password_resets (token_hash);
ALTER TABLE password_resets ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_resets FORCE ROW LEVEL SECURITY;
REVOKE ALL ON password_resets FROM app_user, app_auth, app_jobs, PUBLIC;
GRANT SELECT, INSERT, UPDATE, DELETE ON password_resets TO app_auth;
GRANT SELECT, UPDATE ON password_resets TO app_user;
GRANT UPDATE (password_hash) ON users TO app_auth;
DROP POLICY IF EXISTS pr_auth ON password_resets;
CREATE POLICY pr_auth ON password_resets FOR ALL TO app_auth USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS pr_reviewer_read ON password_resets;
CREATE POLICY pr_reviewer_read ON password_resets FOR SELECT TO app_user
  USING (app_role() = 'reviewer' AND user_role <> 'patient');
DROP POLICY IF EXISTS pr_reviewer_upd ON password_resets;
CREATE POLICY pr_reviewer_upd ON password_resets FOR UPDATE TO app_user
  USING (app_role() = 'reviewer' AND user_role <> 'patient')
  WITH CHECK (app_role() = 'reviewer');
