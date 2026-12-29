"""Platform reviewer: verifies clinics and doctors. Reviewers never see patient data (RLS gives them clinics and doctors only)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import audit
from ..db import Claims, tx
from ..deps import reviewer_only
from ..errors import bad, not_found
from ..util import now_utc

router = APIRouter(prefix="/admin", tags=["reviewer"])

TRANSITIONS = {
    "start_review": ({"submitted"}, "under_review"),
    "verify": ({"under_review", "submitted"}, "verified"),
    "reject": ({"under_review", "submitted"}, "rejected"),
    "suspend": ({"verified"}, "suspended"),
    "reinstate": ({"suspended"}, "verified"),
}


class Decision(BaseModel):
    action: str
    note: str | None = None


class DoctorDecision(BaseModel):
    decision: str
    note: str | None = None


@router.get("/clinics")
def list_clinics(status: str | None = None, c: Claims = Depends(reviewer_only)):
    with tx(c) as conn:
        rows = conn.execute("SELECT id, name, city, status, template_key, reg_ref_masked, created_at FROM clinics "
                            "WHERE (%s::text IS NULL OR status=%s) AND status <> 'draft' ORDER BY created_at DESC LIMIT 200", (status, status)).fetchall()
    return [{**r, "id": str(r["id"])} for r in rows]


@router.get("/clinics/{clinic_id}")
def clinic_detail(clinic_id: str, c: Claims = Depends(reviewer_only)):
    with tx(c) as conn:
        cl = conn.execute("SELECT id, name, city, address, phone, status, template_key, reg_ref_masked, review_note, created_at FROM clinics WHERE id=%s", (clinic_id,)).fetchone()
        if not cl:
            raise not_found("clinic not found")
        docs = conn.execute("SELECT id, name, specialty, council, reg_no_masked, verification FROM doctors WHERE clinic_id=%s ORDER BY name", (clinic_id,)).fetchall()
    return {"clinic": {**cl, "id": str(cl["id"])}, "doctors": [{**d, "id": str(d["id"])} for d in docs]}


@router.post("/clinics/{clinic_id}/decision")
def decide(clinic_id: str, b: Decision, c: Claims = Depends(reviewer_only)):
    if b.action not in TRANSITIONS:
        raise bad(f"action must be one of: {', '.join(TRANSITIONS)}")
    allowed, new = TRANSITIONS[b.action]
    with tx(c) as conn:
        cl = conn.execute("SELECT id, status FROM clinics WHERE id=%s", (clinic_id,)).fetchone()
        if not cl:
            raise not_found("clinic not found")
        if cl["status"] not in allowed:
            raise bad(f"cannot {b.action.replace('_', ' ')} a clinic that is {cl['status'].replace('_', ' ')}", 409)
        if b.action in ("verify", "reinstate"):
            n = conn.execute("SELECT count(*) AS n FROM doctors WHERE clinic_id=%s AND verification='verified'", (clinic_id,)).fetchone()["n"]
            if not n:
                raise bad("verify at least one doctor first", 409)
        if b.action in ("reject", "suspend") and not (b.note or "").strip():
            raise bad("write a short reason for the clinic", 400)
        conn.execute("UPDATE clinics SET status=%s, review_note=%s, verified_at=CASE WHEN %s='verified' THEN %s ELSE verified_at END WHERE id=%s",
                     (new, b.note, new, now_utc(), clinic_id))
        audit.log(conn, c, f"clinic.{b.action}", "clinic", clinic_id, {"note": b.note}, clinic_id=clinic_id)
    return {"status": new}


@router.post("/doctors/{doctor_id}/verify")
def verify_doctor(doctor_id: str, b: DoctorDecision, c: Claims = Depends(reviewer_only)):
    if b.decision not in ("verified", "rejected"):
        raise bad("decision must be verified or rejected")
    with tx(c) as conn:
        d = conn.execute("UPDATE doctors SET verification=%s WHERE id=%s RETURNING id, clinic_id", (b.decision, doctor_id)).fetchone()
        if not d:
            raise not_found("doctor not found")
        audit.log(conn, c, f"doctor.{b.decision}", "doctor", doctor_id, {"note": b.note}, clinic_id=d["clinic_id"])
    return {"verification": b.decision}
