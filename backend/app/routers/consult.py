"""Consultation: encounter fields come from the clinic's template; prescriptions / exercise plans; history."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import audit
from ..db import Claims, tx
from ..deps import cfg_of, load_clinic, patient_only, staff
from ..errors import bad, forbidden, not_found

router = APIRouter(tags=["consultation"])


class EncounterIn(BaseModel):
    data: dict


class RxItem(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    detail: str | None = Field(default=None, max_length=160)   # dose / frequency / days, or sets / reps for an exercise plan


class RxIn(BaseModel):
    items: list[RxItem] = Field(min_length=1, max_length=30)
    notes: str | None = Field(default=None, max_length=500)


def _own_or_owner(conn, c: Claims, appt: dict) -> None:
    if c.role == "receptionist":
        raise forbidden("clinical notes are for doctors")
    if c.role == "doctor":
        d = conn.execute("SELECT user_id FROM doctors WHERE id=%s", (appt["doctor_id"],)).fetchone()
        if not d or str(d["user_id"]) != c.user_id:
            raise forbidden("this patient is in another doctor's queue")


def _clean(fields: list[dict], data: dict) -> dict:
    known = {f["key"]: f for f in fields}
    out = {}
    for k, v in data.items():
        if k not in known:
            raise bad(f"unknown field '{k}' for this clinic type")
        if known[k]["type"] == "number":
            try:
                out[k] = float(v) if v not in (None, "") else None
            except (TypeError, ValueError):
                raise bad(f"'{known[k]['label']}' must be a number")
        else:
            out[k] = None if v is None else str(v)[:2000]
    return out


@router.get("/appointments/{appt_id}/encounter")
def get_encounter(appt_id: str, c: Claims = Depends(staff)):
    with tx(c) as conn:
        a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
        if not a:
            raise not_found("appointment not found")
        _own_or_owner(conn, c, a)
        cfg = cfg_of(load_clinic(conn, c.clinic_id))
        e = conn.execute("SELECT * FROM encounters WHERE appointment_id=%s", (appt_id,)).fetchone()
        rx = conn.execute("SELECT id, doc_type, items, notes, created_at FROM prescriptions WHERE encounter_id=%s ORDER BY created_at", (e["id"],)).fetchall() if e else []
    return {"fields": cfg["encounter_fields"], "document": cfg["document"], "data": e["data"] if e else {}, "documents": [{**r, "id": str(r["id"])} for r in rx]}


@router.put("/appointments/{appt_id}/encounter")
def save_encounter(appt_id: str, b: EncounterIn, c: Claims = Depends(staff)):
    with tx(c) as conn:
        a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
        if not a:
            raise not_found("appointment not found")
        _own_or_owner(conn, c, a)
        if a["status"] not in ("in_consult", "done"):
            raise bad("call the patient before writing the consultation", 409)
        cfg = cfg_of(load_clinic(conn, c.clinic_id))
        data = _clean(cfg["encounter_fields"], b.data)
        conn.execute("INSERT INTO encounters (clinic_id, appointment_id, doctor_id, patient_id, data) VALUES (%s,%s,%s,%s,%s) "
                     "ON CONFLICT (appointment_id) DO UPDATE SET data=EXCLUDED.data, updated_at=now()",
                     (c.clinic_id, appt_id, a["doctor_id"], a["patient_id"], __import__("json").dumps(data)))
        audit.log(conn, c, "encounter.saved", "appointment", appt_id)
    return {"ok": True}


@router.post("/appointments/{appt_id}/prescription")
def add_prescription(appt_id: str, b: RxIn, c: Claims = Depends(staff)):
    import json
    with tx(c) as conn:
        a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
        if not a:
            raise not_found("appointment not found")
        _own_or_owner(conn, c, a)
        e = conn.execute("SELECT id FROM encounters WHERE appointment_id=%s", (appt_id,)).fetchone()
        if not e:
            raise bad("save the consultation notes first", 409)
        cfg = cfg_of(load_clinic(conn, c.clinic_id))
        r = conn.execute("INSERT INTO prescriptions (clinic_id, encounter_id, patient_id, doc_type, items, notes) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                         (c.clinic_id, e["id"], a["patient_id"], cfg["document"]["type"], json.dumps([i.model_dump() for i in b.items]), b.notes)).fetchone()
        audit.log(conn, c, "document.issued", "prescription", r["id"])
    return {"id": str(r["id"]), "doc_type": cfg["document"]["type"]}


@router.get("/patients/{patient_id}/history")
def history(patient_id: str, c: Claims = Depends(staff)):
    """Previous visits at this clinic, for the doctor. Receptionists see visit dates only, not clinical data."""
    with tx(c) as conn:
        if not conn.execute("SELECT 1 FROM patients WHERE id=%s", (patient_id,)).fetchone():
            raise not_found("patient not found")
        visits = conn.execute(
            """SELECT a.id, a.day, a.token, a.visit_type, a.status, d.name AS doctor_name, e.data AS encounter,
                      (SELECT coalesce(json_agg(json_build_object('doc_type', r.doc_type, 'items', r.items, 'notes', r.notes)), '[]'::json)
                       FROM prescriptions r WHERE r.encounter_id = e.id) AS documents
               FROM appointments a JOIN doctors d ON d.id = a.doctor_id LEFT JOIN encounters e ON e.appointment_id = a.id
               WHERE a.patient_id = %s AND a.status = 'done' ORDER BY a.day DESC LIMIT 30""", (patient_id,)).fetchall()
    if c.role == "receptionist":
        visits = [{k: v for k, v in x.items() if k not in ("encounter", "documents")} for x in visits]
    return [{**v, "id": str(v["id"])} for v in visits]


@router.get("/me/prescriptions")
def my_documents(c: Claims = Depends(patient_only)):
    with tx(c) as conn:
        rows = conn.execute("""SELECT r.id, r.doc_type, r.items, r.notes, r.created_at, cl.name AS clinic_name FROM prescriptions r
                               LEFT JOIN clinics cl ON cl.id = r.clinic_id ORDER BY r.created_at DESC LIMIT 100""").fetchall()
    return [{**r, "id": str(r["id"])} for r in rows]
