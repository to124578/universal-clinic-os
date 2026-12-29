"""Tenant isolation is enforced by PostgreSQL itself. These tests talk to the database directly, as the restricted role."""
import psycopg
import pytest

from app import db
from app.db import Claims
from tests.conftest import today_ist

TENANT_TABLES = ["patients", "appointments", "waitlist", "encounters", "prescriptions", "invoices", "payments", "notifications", "counters", "audit_log"]


def populate(api, cl, patient_token, slot="09:30"):
    a = api.post("/bookings", patient_token, json={"clinic_id": cl["clinic_id"], "doctor_id": cl["doctor_id"], "day": str(today_ist()), "slot_start": slot,
                                                   "visit_type": "new", "consent": True}).json()
    inv = api.post("/invoices", cl["desk"], json={"appointment_id": a["id"]}).json()
    return a, inv


def test_staff_of_one_clinic_cannot_read_or_write_another(api, make_clinic, new_patient, clock):
    A, B = make_clinic(), make_clinic()
    pa, pb = new_patient("Asha"), new_patient("Bela")
    populate(api, A, pa[0]); populate(api, B, pb[0])
    owner_a = Claims(None, A["clinic_id"], "owner")
    with db.tx(owner_a) as c:
        for t in TENANT_TABLES:
            n = c.execute(f"SELECT count(*) AS n FROM {t} WHERE clinic_id = %s", (B["clinic_id"],)).fetchone()["n"]
            assert n == 0, f"{t}: rows of another clinic are visible"
        assert c.execute("SELECT count(*) AS n FROM appointments WHERE clinic_id=%s", (A["clinic_id"],)).fetchone()["n"] >= 1   # own data is visible
        assert c.execute("UPDATE appointments SET priority=2 WHERE clinic_id=%s", (B["clinic_id"],)).rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db.tx(owner_a) as c:
            c.execute("INSERT INTO patients (clinic_id, name) VALUES (%s, 'Intruder')", (B["clinic_id"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db.tx(owner_a) as c:                       # moving own row into another clinic is also refused
            c.execute("UPDATE patients SET clinic_id=%s WHERE clinic_id=%s", (B["clinic_id"], A["clinic_id"]))


def test_api_level_isolation(api, make_clinic, new_patient, clock):
    A, B = make_clinic(), make_clinic()
    pb = new_patient("Bela")
    a_b, inv_b = populate(api, B, pb[0])
    assert api.get(f"/invoices/{inv_b['id']}", A["desk"], expect=404)                           # invisible, not just forbidden
    api.post(f"/invoices/{inv_b['id']}/payments", A["desk"], expect=404, json={"method": "cash", "amount": 300})
    api.post(f"/appointments/{a_b['id']}/checkin", A["desk"], expect=404)
    api.put(f"/appointments/{a_b['id']}/encounter", A["doctor"], expect=404, json={"data": {}})
    assert api.get("/invoices", A["desk"]).json()["items"] == []


def test_patient_sees_only_own_records(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    p1, p2 = new_patient("Asha"), new_patient("Bela")
    a1, inv1 = populate(api, cl, p1[0], "09:30")
    a2, inv2 = populate(api, cl, p2[0], "09:40")
    assert [x["id"] for x in api.get("/me/appointments", p1[0]).json()] == [a1["id"]]
    assert [x["id"] for x in api.get("/me/invoices", p1[0]).json()] == [inv1["id"]]
    api.get(f"/invoices/{inv2['id']}", p1[0], expect=404)
    api.post(f"/bookings/{a2['id']}/cancel", p1[0], expect=404)
    api.get(f"/invoices/{inv2['id']}/bill.pdf", p1[0], expect=404)
    api.post(f"/invoices/{inv2['id']}/pay-online", p1[0], expect=404)
    api.post(f"/appointments/{a2['id']}/on-my-way", p1[0], expect=404)
    with db.tx(Claims(p1[1], None, "patient")) as c:
        assert c.execute("SELECT count(*) AS n FROM patients").fetchone()["n"] == 1
        assert c.execute("SELECT count(*) AS n FROM notifications").fetchone()["n"] == 0


def test_patients_cannot_use_staff_endpoints(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    p = new_patient()
    api.get("/queue", p[0], expect=403)
    api.post("/invoices", p[0], expect=403, json={"patient_id": "x"})
    api.get("/notifications", p[0], expect=403)
    api.get("/admin/clinics", p[0], expect=403)
    api.get("/clinic", p[0], expect=403)
    api.get("/queue", cl["desk"], expect=200)
    api.get("/clinic/audit", cl["desk"], expect=403)         # receptionist is not the owner
    api.post("/clinic/staff", cl["desk"], expect=403, json={"full_name": "New Person", "email": "x@y.zz", "password": "Clinic-test-91"})


def test_reviewer_and_anonymous_see_no_patient_data(api, make_clinic, new_patient, reviewer, clock):
    cl = make_clinic()
    populate(api, cl, new_patient()[0])
    with db.tx(Claims("00000000-0000-0000-0000-000000000001", None, "reviewer")) as c:
        for t in ("patients", "appointments", "invoices", "payments", "encounters", "prescriptions", "notifications"):
            assert c.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] == 0, t
        assert c.execute("SELECT count(*) AS n FROM clinics").fetchone()["n"] >= 1
    with db.tx() as c:                                                           # anonymous
        for t in ("patients", "appointments", "invoices", "users", "audit_log", "counters"):
            assert c.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] == 0, t


def test_restricted_roles_cannot_bypass_rls():
    with psycopg.connect(db.settings().database_url, autocommit=True) as c:
        for r in ("app_user", "app_auth", "app_jobs"):
            row = c.execute("SELECT rolsuper, rolbypassrls, rolcanlogin FROM pg_roles WHERE rolname=%s", (r,)).fetchone()
            assert row == (False, False, False), r


def test_audit_log_is_append_only(api, make_clinic):
    cl = make_clinic()
    assert api.get("/clinic/audit", cl["owner"]).json()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db.tx(Claims(None, cl["clinic_id"], "owner")) as c:
            c.execute("UPDATE audit_log SET action='x'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db.tx(Claims(None, cl["clinic_id"], "owner")) as c:
            c.execute("DELETE FROM audit_log")


def test_auth_basics(api, new_patient):
    tok, _ = new_patient()
    email = api.get("/auth/me", tok).json()["user"]["email"]
    api.post("/auth/register", expect=409, json={"email": email.upper(), "password": "Clinic-test-91", "full_name": "Dup Email"})
    api.post("/auth/login", expect=401, json={"email": email, "password": "wrong-password"})
    api.post("/auth/login", expect=401, json={"email": "nobody@test.dev", "password": "Clinic-test-91"})
    api.post("/auth/register", expect=422, json={"email": "a@b.cc", "password": "short", "full_name": "Short Pw"})
    api.post("/auth/register", expect=400, json={"email": "not-an-email", "password": "Clinic-test-91", "full_name": "Bad Email"})
    api.get("/auth/me", expect=401)
    api.get("/auth/me", "garbage.token.value", expect=401)
    assert api.post("/auth/login", json={"email": email.upper(), "password": "Clinic-test-91"}).status_code == 200
