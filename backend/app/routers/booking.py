"""Booking, cancellation, waitlist and reception bookings."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import audit, booking as bk
from ..db import Claims, tx
from ..deps import cfg_of, desk, load_clinic, patient_only, system_for
from ..errors import bad, forbidden, not_found
from ..util import at, now_utc

router = APIRouter(tags=["booking"])


class BookIn(BaseModel):
    clinic_id: str
    doctor_id: str
    day: date
    slot_start: str = Field(description="HH:MM")
    visit_type: str
    consent: bool = False


class WaitIn(BaseModel):
    clinic_id: str
    doctor_id: str
    day: date
    visit_type: str


class PatientIn(BaseModel):
    id: str | None = None
    name: str | None = Field(default=None, max_length=80)
    phone: str | None = Field(default=None, max_length=20)
    gender: str | None = None
    birth_year: int | None = None


class DeskBookIn(BaseModel):
    doctor_id: str
    patient: PatientIn
    day: date | None = None
    slot_start: str | None = None
    kind: str = "booked"
    visit_type: str
    priority: int = Field(default=0, ge=0, le=2)
    priority_reason: str | None = None


def _time(s: str | None) -> time | None:
    if s is None:
        return None
    try:
        h, m = s.split(":")
        return time(int(h), int(m))
    except Exception:
        raise bad("slot_start must look like 09:30")


def summary(a: dict, cfg: dict | None = None) -> dict:
    return {"id": str(a["id"]), "token": a["token"], "token_void": a["token_void"], "status": a["status"], "day": str(a["day"]),
            "slot_start": a["slot_start"].strftime("%H:%M") if a["slot_start"] else None, "kind": a["kind"], "visit_type": a["visit_type"],
            "eta": a["eta"], "window_start": a["window_start"], "window_end": a["window_end"], "ahead": a["ahead"], "on_my_way": a["on_my_way"],
            "doctor_id": str(a["doctor_id"]), "clinic_id": str(a["clinic_id"])}


@router.post("/bookings")
def book_online(b: BookIn, c: Claims = Depends(patient_only)):
    """Patient books. Step 1 (as the patient): take the slot and the token in one transaction. Step 2 (as the clinic's system role): estimate + confirm."""
    if not b.consent:
        raise bad("please accept the privacy notice to book")
    pc = Claims(c.user_id, b.clinic_id, "patient")
    with tx(pc) as conn:
        clinic = load_clinic(conn, b.clinic_id)
        cfg = cfg_of(clinic)
        u = conn.execute("SELECT full_name, phone FROM users WHERE id=%s", (c.user_id,)).fetchone()
        p = conn.execute("SELECT id FROM patients WHERE user_id=%s AND clinic_id=%s", (c.user_id, b.clinic_id)).fetchone()
        if not p:
            p = conn.execute("INSERT INTO patients (clinic_id, user_id, name, phone, consent_at) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                             (b.clinic_id, c.user_id, u["full_name"], u["phone"], now_utc())).fetchone()
        a = bk.book(conn, clinic, cfg, doctor_id=b.doctor_id, patient_id=p["id"], day=b.day, slot_start=_time(b.slot_start),
                    visit_type=b.visit_type, kind="booked", source="online")
        audit.log(conn, pc, "booking.created", "appointment", a["id"])
    with tx(system_for(b.clinic_id)) as conn:
        a = bk.finish_booking(conn, clinic, cfg, a["id"])
    return summary(a)


@router.get("/me/appointments")
def my_appointments(c: Claims = Depends(patient_only)):
    with tx(c) as conn:
        rows = conn.execute(
            """SELECT a.*, cl.name AS clinic_name, d.name AS doctor_name FROM appointments a
               JOIN clinics cl ON cl.id = a.clinic_id JOIN doctors d ON d.id = a.doctor_id
               ORDER BY a.day DESC, a.slot_start NULLS LAST LIMIT 100""").fetchall()
    return [{**summary(r), "clinic_name": r["clinic_name"], "doctor_name": r["doctor_name"]} for r in rows]


@router.post("/bookings/{appt_id}/cancel")
def cancel(appt_id: str, reason: str | None = None, c: Claims = Depends(patient_only)):
    with tx(c) as conn:
        a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()   # RLS: only the patient's own
    if not a:
        raise not_found("appointment not found")
    if a["status"] not in ("booked", "checked_in"):
        raise bad(f"this appointment is {a['status'].replace('_', ' ')} and cannot be cancelled", 409)
    pc = Claims(c.user_id, str(a["clinic_id"]), "patient")
    with tx(pc) as conn:
        clinic = load_clinic(conn, a["clinic_id"])
        cfg = cfg_of(clinic)
        if a["slot_start"]:
            cutoff = at(a["day"], a["slot_start"], cfg) - timedelta(minutes=cfg["booking"]["cancel_cutoff_minutes"])
            if now_utc() > cutoff:
                raise bad(f"online cancellation closes {cfg['booking']['cancel_cutoff_minutes']} minutes before the slot; please call the clinic", 409)
        bk.cancel(conn, a, reason)
        audit.log(conn, pc, "booking.cancelled", "appointment", a["id"])
    with tx(system_for(a["clinic_id"])) as conn:
        from .. import notify
        notify.enqueue(conn, clinic, cfg, a, "cancelled")
        promoted = bk.promote_waitlist(conn, clinic, cfg, a)
    return {"cancelled": True, "slot_reassigned": bool(promoted)}


@router.post("/waitlist")
def join_waitlist(b: WaitIn, c: Claims = Depends(patient_only)):
    pc = Claims(c.user_id, b.clinic_id, "patient")
    with tx(pc) as conn:
        clinic = load_clinic(conn, b.clinic_id)
        cfg = cfg_of(clinic)
        if b.visit_type not in cfg["visit_types"]:
            raise bad("unknown visit type")
        u = conn.execute("SELECT full_name, phone FROM users WHERE id=%s", (c.user_id,)).fetchone()
        p = conn.execute("SELECT id FROM patients WHERE user_id=%s AND clinic_id=%s", (c.user_id, b.clinic_id)).fetchone() or \
            conn.execute("INSERT INTO patients (clinic_id, user_id, name, phone, consent_at) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                         (b.clinic_id, c.user_id, u["full_name"], u["phone"], now_utc())).fetchone()
        if conn.execute("SELECT 1 FROM waitlist WHERE patient_id=%s AND doctor_id=%s AND day=%s AND status='waiting'", (p["id"], b.doctor_id, b.day)).fetchone():
            raise bad("you are already on the waitlist for that day", 409)
        w = conn.execute("INSERT INTO waitlist (clinic_id, doctor_id, patient_id, day, visit_type) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                         (b.clinic_id, b.doctor_id, p["id"], b.day, b.visit_type)).fetchone()
    return {"id": str(w["id"])}


@router.post("/reception/bookings")
def desk_booking(b: DeskBookIn, c: Claims = Depends(desk)):
    """Reception books by phone or registers a walk-in. Works in a sandbox clinic too (patients are then marked sandbox)."""
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        cfg = cfg_of(clinic)
        sandbox = clinic["status"] != "verified"
        if b.patient.id:
            p = conn.execute("SELECT id FROM patients WHERE id=%s", (b.patient.id,)).fetchone()
            if not p:
                raise not_found("patient not found")
        else:
            if not (b.patient.name or "").strip():
                raise bad("patient name is required")
            p = None
            if b.patient.phone:
                p = conn.execute("SELECT id FROM patients WHERE phone=%s AND lower(name)=lower(%s) LIMIT 1", (b.patient.phone, b.patient.name.strip())).fetchone()
            if not p:
                p = conn.execute("INSERT INTO patients (clinic_id, name, phone, gender, birth_year, consent_at, is_sandbox) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                                 (c.clinic_id, b.patient.name.strip(), b.patient.phone, b.patient.gender, b.patient.birth_year, now_utc(), sandbox)).fetchone()
        day = b.day or bk.local_today(cfg)
        a = bk.book(conn, clinic, cfg, doctor_id=b.doctor_id, patient_id=p["id"], day=day, slot_start=_time(b.slot_start), visit_type=b.visit_type,
                    kind=b.kind, source="reception", priority=b.priority, priority_reason=b.priority_reason)
        audit.log(conn, c, "booking.created_by_desk", "appointment", a["id"])
        a = bk.finish_booking(conn, clinic, cfg, a["id"])     # staff already have the rights, so one transaction is enough
    return summary(a)


@router.get("/reception/patients")
def find_patients(q: str, c: Claims = Depends(desk)):
    if len(q.strip()) < 2:
        raise bad("type at least 2 characters")
    with tx(c) as conn:
        rows = conn.execute("SELECT id, name, phone, gender, birth_year FROM patients WHERE name ILIKE %s OR phone LIKE %s ORDER BY name LIMIT 20",
                            (f"%{q}%", f"%{q}%")).fetchall()
    return [{**r, "id": str(r["id"])} for r in rows]


@router.get("/reception/slots")
def desk_slots(doctor_id: str, day: date, c: Claims = Depends(desk)):
    """Free slots for staff (also works while the clinic is still in its sandbox)."""
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        if not conn.execute("SELECT 1 FROM doctors WHERE id=%s", (doctor_id,)).fetchone():
            raise not_found("doctor not found")
        return {"day": str(day), "slots": bk.slots_for(conn, cfg_of(clinic), doctor_id, day, now_utc())}
