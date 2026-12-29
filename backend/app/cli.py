"""Command line helpers.  python -m app.cli initdb   |   python -m app.cli seed"""
import csv
import json
import os
import pathlib
import sys

import psycopg
import psycopg.sql

from .config import settings
from .security import hash_password

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
SCHEMA = pathlib.Path(__file__).resolve().parent.parent / "db" / "schema.sql"
PW = "demo-pass-123"


def initdb() -> None:
    with psycopg.connect(settings().admin_database_url, autocommit=True) as c:
        c.execute(SCHEMA.read_text())
        pw = os.environ.get("APP_DB_PASSWORD")
        if pw:   # least-privilege login for the web app: not a superuser, no table rights of its own, can only SET ROLE into the RLS-bound roles
            c.execute(psycopg.sql.SQL("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='clinic_app') THEN CREATE ROLE clinic_app LOGIN; END IF; END $$"))
            c.execute(psycopg.sql.SQL("ALTER ROLE clinic_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT PASSWORD {}").format(psycopg.sql.Literal(pw)))
            c.execute("GRANT app_user, app_auth, app_jobs TO clinic_app")
            c.execute(psycopg.sql.SQL("GRANT CONNECT ON DATABASE {} TO clinic_app").format(psycopg.sql.Identifier(c.info.dbname)))
            c.execute("GRANT USAGE ON SCHEMA public TO clinic_app")
            print("restricted app login 'clinic_app' ready")
    print("schema applied")


def _load_datasets(c) -> None:
    """Synthetic sample patients and each clinic's fee list, from backend/data/*.csv."""
    clinics = {slug: cid for cid, slug in c.execute("SELECT id, slug FROM clinics").fetchall()}
    for row in csv.DictReader(open(DATA / "patients_sample.csv", encoding="utf-8")):
        if row["clinic_slug"] in clinics:
            c.execute("INSERT INTO patients (clinic_id,name,phone,gender,birth_year,consent_at) VALUES (%s,%s,%s,%s,%s,now())",
                      (clinics[row["clinic_slug"]], row["name"], row["phone"], row["gender"], int(row["birth_year"])))
    for slug, fname in (("sunrise-family-clinic", "fees_general_opd.csv"), ("flexcare-physio", "fees_physiotherapy.csv")):
        fees = [{"name": r["name"], "amount": float(r["amount"])} for r in csv.DictReader(open(DATA / fname, encoding="utf-8"))]
        if slug in clinics:
            c.execute("UPDATE clinics SET config = coalesce(config,'{}'::jsonb) || %s::jsonb WHERE id=%s", (json.dumps({"fees": fees}), clinics[slug]))


def _admin_only() -> None:
    """Clean install: no demo data; optionally one platform reviewer from ADMIN_EMAIL / ADMIN_PASSWORD."""
    email, pw = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
    if not (email and pw):
        print("SEED_DEMO=0: no demo data, no reviewer created (set ADMIN_EMAIL and ADMIN_PASSWORD to create one)")
        return
    with psycopg.connect(settings().admin_database_url, autocommit=True) as c:
        if not c.execute("SELECT 1 FROM users WHERE lower(email)=lower(%s)", (email,)).fetchone():
            c.execute("INSERT INTO users (role,email,password_hash,full_name) VALUES ('reviewer',%s,%s,'Platform Reviewer')", (email, hash_password(pw)))
    print("reviewer account ready:", email)


def seed() -> None:
    """Demo data for the showcase: a reviewer, two VERIFIED clinics (General OPD and Physiotherapy), staff, doctors, a patient."""
    if os.environ.get("SEED_DEMO", "1") == "0":
        return _admin_only()
    with psycopg.connect(settings().admin_database_url, autocommit=True) as c:
        if c.execute("SELECT 1 FROM users WHERE email='reviewer@demo.dev'").fetchone():
            print("already seeded")
            return
        h = hash_password(PW)
        c.execute("INSERT INTO users (role,email,password_hash,full_name) VALUES ('reviewer','reviewer@demo.dev',%s,'Platform Reviewer')", (h,))
        c.execute("INSERT INTO users (role,email,phone,password_hash,full_name) VALUES ('patient','patient@demo.dev','+919800000001',%s,'Asha Patil')", (h,))
        for slug, name, tpl, city, doc, spec, vpa, fee in (
                ("sunrise-family-clinic", "Sunrise Family Clinic", "general_opd", "Dehradun", "Dr. Meera Rao", "General Physician", "sunrise@upi", None),
                ("flexcare-physio", "FlexCare Physiotherapy", "physiotherapy", "Dehradun", "Dr. Arjun Nair", "Physiotherapist", "flexcare@upi", None)):
            cid = c.execute("INSERT INTO clinics (name,slug,status,template_key,city,address,phone,upi_vpa,reg_ref_masked,verified_at) "
                            "VALUES (%s,%s,'verified',%s,%s,'12 Rajpur Road','+911352000000',%s,'*******456',now()) RETURNING id", (name, slug, tpl, city, vpa)).fetchone()[0]
            key = slug.split("-")[0]
            owner = c.execute("INSERT INTO users (clinic_id,role,email,password_hash,full_name) VALUES (%s,'owner',%s,%s,'Clinic Owner') RETURNING id", (cid, f"owner@{key}.dev", h)).fetchone()[0]
            c.execute("UPDATE clinics SET owner_id=%s WHERE id=%s", (owner, cid))
            c.execute("INSERT INTO users (clinic_id,role,email,password_hash,full_name) VALUES (%s,'receptionist',%s,%s,'Ravi Desk')", (cid, f"desk@{key}.dev", h))
            du = c.execute("INSERT INTO users (clinic_id,role,email,password_hash,full_name) VALUES (%s,'doctor',%s,%s,%s) RETURNING id", (cid, f"doctor@{key}.dev", h, doc)).fetchone()[0]
            did = c.execute("INSERT INTO doctors (clinic_id,user_id,name,specialty,council,reg_no_masked,verification) VALUES (%s,%s,%s,%s,'State Council','******789','verified') RETURNING id",
                            (cid, du, doc, spec)).fetchone()[0]
            for wd in range(0, 6):   # Monday to Saturday
                c.execute("INSERT INTO doctor_schedules (clinic_id,doctor_id,weekday,start_time,end_time) VALUES (%s,%s,%s,'09:00','13:00'),(%s,%s,%s,'16:00','19:00')", (cid, did, wd, cid, did, wd))
        _load_datasets(c)
    print(f"seeded. every demo account uses the password: {PW}")
    print("  reviewer@demo.dev | patient@demo.dev | owner@sunrise.dev desk@sunrise.dev doctor@sunrise.dev | owner@flexcare.dev desk@flexcare.dev doctor@flexcare.dev")


if __name__ == "__main__":
    {"initdb": initdb, "seed": seed}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
