import os
import pathlib
import threading
from datetime import datetime, time, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5433/clinic_test")
os.environ["DATABASE_URL"] = TEST_URL
os.environ.setdefault("GATEWAY_MODE", "test")
os.environ["AUTH_RATE_PER_MIN"] = "100000"
os.environ["RATE_PER_MIN"] = "100000"

from app import db, protect, util  # noqa: E402
from app.main import app  # noqa: E402
from app.security import hash_password  # noqa: E402

SCHEMA = (pathlib.Path(__file__).parent.parent / "db" / "schema.sql").read_text()
IST = util.ZoneInfo("Asia/Kolkata")


@pytest.fixture(scope="session", autouse=True)
def database():
    db.close_pool()
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        c.execute(SCHEMA)
        c.execute("INSERT INTO users (role, email, password_hash, full_name) VALUES ('reviewer','reviewer@test.dev',%s,'Reviewer')", (hash_password("reviewer-pass"),))
    yield
    db.close_pool()


class Clock:
    """Frozen clock: 09:00 IST today. Tests move it forward explicitly."""
    def __init__(self):
        today = datetime.now(IST).date()
        self.t = datetime.combine(today, time(9, 0), tzinfo=IST)

    def now(self):
        return self.t

    def advance(self, mins: float):
        self.t += timedelta(minutes=mins)


@pytest.fixture(autouse=True)
def _fresh_limits():
    protect.reset()
    yield


@pytest.fixture()
def clock():
    c = Clock()
    util._clock = c.now
    yield c
    util._clock = None


@pytest.fixture(scope="session")
def client(database):
    with TestClient(app) as c:
        yield c


class Api:
    def __init__(self, client):
        self.c = client

    def call(self, method, path, token=None, expect=None, **kw):
        h = {"Authorization": f"Bearer {token}"} if token else {}
        h.update(kw.pop("headers", {}))
        r = self.c.request(method, "/api" + path, headers=h, **kw)
        if expect is not None:
            assert r.status_code == expect, f"{method} {path} -> {r.status_code} {r.text[:300]}"
        return r

    def get(self, path, token=None, expect=200, **kw):
        return self.call("GET", path, token, expect, **kw)

    def post(self, path, token=None, expect=200, **kw):
        return self.call("POST", path, token, expect, **kw)

    def put(self, path, token=None, expect=200, **kw):
        return self.call("PUT", path, token, expect, **kw)


@pytest.fixture(scope="session")
def api(client):
    return Api(client)


_n = [0]


def uniq(prefix="u"):
    _n[0] += 1
    return f"{prefix}{_n[0]}-{threading.get_ident() % 1000}"


@pytest.fixture(scope="session")
def reviewer(api):
    return api.post("/auth/login", json={"email": "reviewer@test.dev", "password": "reviewer-pass"}).json()["token"]


@pytest.fixture()
def new_patient(api):
    def make(name="Asha Patil", phone="+919800000001"):
        r = api.post("/auth/register", json={"email": f"{uniq('p')}@test.dev", "password": "Clinic-test-91", "full_name": name, "phone": phone}).json()
        return r["token"], r["user"]["id"]
    return make


@pytest.fixture()
def make_clinic(api, reviewer):
    """Creates a clinic through the real onboarding flow and verifies it (or leaves it in sandbox)."""
    def make(template="general_opd", verify=True, name=None):
        name = name or f"{template.replace('_', ' ').title()} {uniq('c')}"
        r = api.post("/auth/register-clinic", json={
            "owner": {"email": f"{uniq('o')}@test.dev", "password": "Clinic-test-91", "full_name": "Owner One", "phone": "+919811111111"},
            "clinic": {"name": name, "template_key": template, "city": "Dehradun", "address": "12 Rajpur Road", "phone": "+911352000000", "upi_vpa": "clinic@upi", "reg_ref": "UK-REG-123456"}}).json()
        owner = r["token"]
        cid = r["user"]["clinic_id"]
        doc_email = f"{uniq('d')}@test.dev"
        d = api.post("/clinic/doctors", owner, json={"name": "Dr. Meera Rao", "specialty": "General", "council": "UK Medical Council", "reg_no": "UKMC-778899",
                                                    "login_email": doc_email, "login_password": "Clinic-test-91"}).json()
        did = d["id"]
        api.put(f"/clinic/doctors/{did}/schedule", owner, json=[{"weekday": w, "start": "09:00", "end": "13:00"} for w in range(7)])
        rec_email = f"{uniq('r')}@test.dev"
        api.post("/clinic/staff", owner, json={"full_name": "Ravi Desk", "email": rec_email, "password": "Clinic-test-91"})
        doctor_token = api.post("/auth/login", json={"email": doc_email, "password": "Clinic-test-91"}).json()["token"]
        desk_token = api.post("/auth/login", json={"email": rec_email, "password": "Clinic-test-91"}).json()["token"]
        if verify:
            api.post("/clinic/submit", owner)
            api.post(f"/admin/doctors/{did}/verify", reviewer, json={"decision": "verified"})
            api.post(f"/admin/clinics/{cid}/decision", reviewer, json={"action": "verify"})
        return {"owner": owner, "doctor": doctor_token, "desk": desk_token, "clinic_id": cid, "doctor_id": did}
    return make


def today_ist():
    return util.now_utc().astimezone(IST).date()
