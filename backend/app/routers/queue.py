"""Live queue: check-in, call next, finish, no-show, priority. Every change recomputes the estimates of that doctor-day."""
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import audit, eta as eta_mod, notify
from ..db import Claims, tx
from ..deps import cfg_of, desk, load_clinic, patient_only, staff, system_for
from ..errors import bad, forbidden, not_found
from ..util import at, local_today, now_utc
from .booking import summary

router = APIRouter(tags=["queue"])


class PriorityIn(BaseModel):
    priority: int = Field(ge=0, le=2, description="0 normal, 1 senior/child, 2 emergency")
    reason: str = Field(min_length=3, max_length=120)


def _appt(conn, appt_id) -> dict:
    a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
    if not a:
        raise not_found("appointment not found")
    return a


def _refresh(conn, clinic, cfg, a) -> dict:
    eta_mod.recompute(conn, clinic, cfg, a["doctor_id"], a["day"])
    return _appt(conn, a["id"])


@router.get("/queue")
def queue(doctor_id: str | None = None, c: Claims = Depends(staff)):
    """Today's list for one doctor (or all). The doctor role only ever sees its own doctor profile's queue."""
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        cfg = cfg_of(clinic)
        if c.role == "doctor":
            d = conn.execute("SELECT id FROM doctors WHERE user_id=%s", (c.user_id,)).fetchone()
            if not d:
                raise forbidden("no doctor profile is linked to this login")
            doctor_id = str(d["id"])
        rows = conn.execute(
            """SELECT a.*, p.name AS patient_name, p.phone AS patient_phone, d.name AS doctor_name FROM appointments a
               JOIN patients p ON p.id = a.patient_id JOIN doctors d ON d.id = a.doctor_id
               WHERE a.day = %s AND (%s::uuid IS NULL OR a.doctor_id = %s) ORDER BY a.status = 'done', a.status = 'cancelled', a.eta NULLS LAST, a.created_at""",
            (local_today(cfg), doctor_id, doctor_id)).fetchall()
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("booked", "checked_in", "in_consult", "done", "cancelled", "no_show")}
    return {"counts": counts, "items": [{**summary(r), "patient_id": str(r["patient_id"]), "patient_name": r["patient_name"], "patient_phone": r["patient_phone"], "doctor_name": r["doctor_name"],
                                         "priority": r["priority"], "priority_reason": r["priority_reason"]} for r in rows]}


@router.post("/appointments/{appt_id}/checkin")
def checkin(appt_id: str, c: Claims = Depends(desk)):
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id); cfg = cfg_of(clinic)
        a = _appt(conn, appt_id)
        if a["status"] != "booked":
            raise bad(f"cannot check in an appointment that is {a['status'].replace('_', ' ')}", 409)
        conn.execute("UPDATE appointments SET status='checked_in', checked_in_at=%s WHERE id=%s", (now_utc(), appt_id))
        audit.log(conn, c, "queue.checkin", "appointment", appt_id)
        return summary(_refresh(conn, clinic, cfg, a))


@router.post("/appointments/{appt_id}/on-my-way")
def on_my_way(appt_id: str, c: Claims = Depends(patient_only)):
    with tx(c) as conn:
        a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
        if not a:
            raise not_found("appointment not found")
        if a["status"] != "booked":
            raise bad("only a booked appointment can be marked", 409)
        conn.execute("UPDATE appointments SET on_my_way=true WHERE id=%s", (appt_id,))
    return {"ok": True}


@router.post("/queue/call-next")
def call_next(doctor_id: str, c: Claims = Depends(staff)):
    """Call the first checked-in patient in queue order. A doctor can only call for their own profile."""
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id); cfg = cfg_of(clinic)
        if c.role == "doctor":
            d = conn.execute("SELECT id FROM doctors WHERE user_id=%s", (c.user_id,)).fetchone()
            if not d or str(d["id"]) != doctor_id:
                raise forbidden("you can only call patients of your own queue")
        today = local_today(cfg)
        if conn.execute("SELECT 1 FROM appointments WHERE doctor_id=%s AND day=%s AND status='in_consult'", (doctor_id, today)).fetchone():
            raise bad("finish the current consultation first", 409)
        rows = conn.execute("SELECT * FROM appointments WHERE doctor_id=%s AND day=%s AND status='checked_in'", (doctor_id, today)).fetchall()
        if not rows:
            raise bad("no checked-in patients are waiting", 409)
        items = [eta_mod.Item(str(r["id"]), r["kind"], at(today, r["slot_start"], cfg) if r["slot_start"] else None, r["created_at"], r["priority"], 0) for r in rows]
        first = eta_mod.order(items)[0]
        a = _appt(conn, first.id)
        conn.execute("UPDATE appointments SET status='in_consult', started_at=%s WHERE id=%s", (now_utc(), a["id"]))
        notify.enqueue(conn, clinic, cfg, a, "called")
        audit.log(conn, c, "queue.call", "appointment", a["id"])
        return summary(_refresh(conn, clinic, cfg, a))


@router.post("/appointments/{appt_id}/finish")
def finish(appt_id: str, c: Claims = Depends(staff)):
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id); cfg = cfg_of(clinic)
        a = _appt(conn, appt_id)
        if a["status"] != "in_consult":
            raise bad("only a consultation in progress can be finished", 409)
        conn.execute("UPDATE appointments SET status='done', ended_at=%s WHERE id=%s", (now_utc(), appt_id))
        audit.log(conn, c, "queue.finish", "appointment", appt_id)
        return summary(_refresh(conn, clinic, cfg, a))


@router.post("/appointments/{appt_id}/no-show")
def no_show(appt_id: str, c: Claims = Depends(desk)):
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id); cfg = cfg_of(clinic)
        a = _appt(conn, appt_id)
        if a["status"] not in ("booked", "checked_in"):
            raise bad(f"this appointment is {a['status'].replace('_', ' ')}", 409)
        conn.execute("UPDATE appointments SET status='no_show' WHERE id=%s", (appt_id,))
        audit.log(conn, c, "queue.no_show", "appointment", appt_id)
        return summary(_refresh(conn, clinic, cfg, a))


@router.post("/appointments/{appt_id}/priority")
def set_priority(appt_id: str, b: PriorityIn, c: Claims = Depends(desk)):
    """Insert a priority case ahead of the queue. The reason is recorded and audited."""
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id); cfg = cfg_of(clinic)
        a = _appt(conn, appt_id)
        if a["status"] not in ("booked", "checked_in"):
            raise bad("only waiting patients can be given priority", 409)
        conn.execute("UPDATE appointments SET priority=%s, priority_reason=%s WHERE id=%s", (b.priority, b.reason, appt_id))
        audit.log(conn, c, "queue.priority", "appointment", appt_id, {"priority": b.priority, "reason": b.reason})
        return summary(_refresh(conn, clinic, cfg, a))


@router.get("/notifications")
def messages(c: Claims = Depends(desk)):
    with tx(c) as conn:
        rows = conn.execute("SELECT id, kind, to_phone, body, status, created_at FROM notifications WHERE clinic_id=%s ORDER BY created_at DESC LIMIT 50", (c.clinic_id,)).fetchall()
    return [{**r, "id": str(r["id"])} for r in rows]
