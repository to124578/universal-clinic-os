"""Clinic setup for the owner: details, configuration overrides, doctors, staff, schedules, submit for review."""
from datetime import time

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import audit
from ..db import Claims, tx
from ..deps import cfg_of, load_clinic, owner_only, staff
from ..errors import bad, not_found
from ..security import hash_password
from ..templates import ConfigError, merged, validate
from ..util import mask
from .auth import EMAIL

router = APIRouter(prefix="/clinic", tags=["clinic"])


class ClinicUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    upi_vpa: str | None = None
    config: dict | None = Field(default=None, description="overrides on top of the template; replaces the previous overrides")


class DoctorIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    specialty: str | None = None
    council: str | None = None
    reg_no: str | None = Field(default=None, description="medical registration number; only a masked form is stored")
    login_email: str | None = None
    login_password: str | None = Field(default=None, min_length=8)


class StaffIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: str
    password: str = Field(min_length=8)
    phone: str | None = None


class SlotIn(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start: str
    end: str


def _t(s: str) -> time:
    try:
        h, m = s.split(":")
        return time(int(h), int(m))
    except Exception:
        raise bad("times must look like 09:30")


@router.get("")
def get_clinic(c: Claims = Depends(staff)):
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        docs = conn.execute("SELECT id, name, specialty, council, reg_no_masked, verification, user_id FROM doctors WHERE clinic_id=%s ORDER BY name", (c.clinic_id,)).fetchall()
        sched = conn.execute("SELECT doctor_id, weekday, to_char(start_time,'HH24:MI') AS start, to_char(end_time,'HH24:MI') AS \"end\" FROM doctor_schedules WHERE clinic_id=%s ORDER BY weekday, start_time", (c.clinic_id,)).fetchall()
    cfg = cfg_of(clinic)
    return {"clinic": {**clinic, "id": str(clinic["id"]), "owner_id": str(clinic["owner_id"]) if clinic["owner_id"] else None},
            "config": cfg, "doctors": [{**d, "id": str(d["id"]), "user_id": str(d["user_id"]) if d["user_id"] else None} for d in docs],
            "schedules": [{**s, "doctor_id": str(s["doctor_id"])} for s in sched]}


@router.put("")
def update_clinic(b: ClinicUpdate, c: Claims = Depends(owner_only)):
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        if clinic["status"] in ("submitted", "under_review", "suspended"):
            raise bad(f"the clinic is {clinic['status'].replace('_', ' ')} and cannot be edited now", 409)
        overrides = clinic["config"] if b.config is None else b.config
        try:
            validate(merged(clinic["template_key"], overrides))
        except ConfigError as e:
            raise bad(str(e))
        ver = clinic["config_version"] + (1 if b.config is not None else 0)
        conn.execute("UPDATE clinics SET name=coalesce(%s,name), city=coalesce(%s,city), address=coalesce(%s,address), phone=coalesce(%s,phone), "
                     "upi_vpa=coalesce(%s,upi_vpa), config=%s, config_version=%s WHERE id=%s",
                     (b.name, b.city, b.address, b.phone, b.upi_vpa, __import__("json").dumps(overrides), ver, c.clinic_id))
        audit.log(conn, c, "clinic.updated", "clinic", c.clinic_id, {"config_changed": b.config is not None})
    return {"ok": True, "config_version": ver}


@router.post("/doctors")
def add_doctor(b: DoctorIn, c: Claims = Depends(owner_only)):
    with tx(c) as conn:
        uid = None
        if b.login_email:
            if not EMAIL.match(b.login_email) or not b.login_password:
                raise bad("a doctor login needs a valid email and a password of 8+ characters")
            if conn.execute("SELECT 1 FROM users WHERE lower(email)=lower(%s)", (b.login_email,)).fetchone():
                raise bad("this email is already registered", 409)
            uid = conn.execute("INSERT INTO users (clinic_id, role, email, password_hash, full_name) VALUES (%s,'doctor',%s,%s,%s) RETURNING id",
                               (c.clinic_id, b.login_email.strip(), hash_password(b.login_password), b.name)).fetchone()["id"]
        d = conn.execute("INSERT INTO doctors (clinic_id, user_id, name, specialty, council, reg_no_masked) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                         (c.clinic_id, uid, b.name.strip(), b.specialty, b.council, mask(b.reg_no))).fetchone()
        audit.log(conn, c, "doctor.added", "doctor", d["id"])
    return {"id": str(d["id"]), "verification": "pending"}


@router.post("/staff")
def add_receptionist(b: StaffIn, c: Claims = Depends(owner_only)):
    if not EMAIL.match(b.email):
        raise bad("enter a valid email address")
    with tx(c) as conn:
        if conn.execute("SELECT 1 FROM users WHERE lower(email)=lower(%s)", (b.email,)).fetchone():
            raise bad("this email is already registered", 409)
        u = conn.execute("INSERT INTO users (clinic_id, role, email, phone, password_hash, full_name) VALUES (%s,'receptionist',%s,%s,%s,%s) RETURNING id",
                         (c.clinic_id, b.email.strip(), b.phone, hash_password(b.password), b.full_name)).fetchone()
        audit.log(conn, c, "staff.added", "user", u["id"])
    return {"id": str(u["id"])}


@router.put("/doctors/{doctor_id}/schedule")
def set_schedule(doctor_id: str, slots: list[SlotIn], c: Claims = Depends(owner_only)):
    with tx(c) as conn:
        if not conn.execute("SELECT 1 FROM doctors WHERE id=%s", (doctor_id,)).fetchone():
            raise not_found("doctor not found")
        conn.execute("DELETE FROM doctor_schedules WHERE doctor_id=%s", (doctor_id,))
        for s in slots:
            a, z = _t(s.start), _t(s.end)
            if z <= a:
                raise bad("end time must be after start time")
            conn.execute("INSERT INTO doctor_schedules (clinic_id, doctor_id, weekday, start_time, end_time) VALUES (%s,%s,%s,%s,%s)",
                         (c.clinic_id, doctor_id, s.weekday, a, z))
        audit.log(conn, c, "schedule.set", "doctor", doctor_id)
    return {"ok": True, "count": len(slots)}


@router.post("/submit")
def submit(c: Claims = Depends(owner_only)):
    """Send the clinic for review. Needs at least one doctor with a schedule."""
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        if clinic["status"] not in ("draft", "rejected"):
            raise bad(f"the clinic is already {clinic['status'].replace('_', ' ')}", 409)
        ok = conn.execute("SELECT count(*) AS n FROM doctors d WHERE clinic_id=%s AND EXISTS (SELECT 1 FROM doctor_schedules s WHERE s.doctor_id=d.id)", (c.clinic_id,)).fetchone()["n"]
        if not ok:
            raise bad("add at least one doctor with a weekly schedule before submitting")
        if not (clinic["address"] and clinic["phone"]):
            raise bad("add the clinic's address and phone number before submitting")
        conn.execute("UPDATE clinics SET status='submitted', review_note=NULL WHERE id=%s", (c.clinic_id,))
        audit.log(conn, c, "clinic.submitted", "clinic", c.clinic_id)
    return {"status": "submitted"}


@router.get("/audit")
def audit_trail(c: Claims = Depends(owner_only)):
    with tx(c) as conn:
        rows = conn.execute("SELECT id, actor_role, action, entity, at FROM audit_log WHERE clinic_id=%s ORDER BY id DESC LIMIT 100", (c.clinic_id,)).fetchall()
    return rows
