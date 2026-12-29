"""Open endpoints: clinic directory, doctors, free slots, waiting-room board. Only VERIFIED clinics are listed."""
from datetime import date

from fastapi import APIRouter, Response

from ..booking import slots_for
from ..db import tx
from ..deps import cfg_of, load_clinic
from ..errors import bad, not_found
from ..templates import TEMPLATES, public_view
from ..util import local_today, now_utc

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/templates")
def templates():
    return {k: {"label": v["label"], "visit_types": v["visit_types"], "booking": v["booking"], "document": v["document"], "fees": v["fees"]} for k, v in TEMPLATES.items()}


@router.get("/clinics")
def clinics(q: str | None = None):
    with tx() as conn:
        rows = conn.execute("SELECT id, name, slug, city, template_key FROM clinics WHERE status='verified' "
                            "AND (%s::text IS NULL OR name ILIKE %s OR city ILIKE %s) ORDER BY name LIMIT 100",
                            (q, f"%{q}%", f"%{q}%")).fetchall()
    return [{**r, "id": str(r["id"]), "type": TEMPLATES[r["template_key"]]["label"]} for r in rows]


@router.get("/clinics/{clinic_id}")
def clinic(clinic_id: str):
    with tx() as conn:
        c = load_clinic(conn, clinic_id)
        if c["status"] != "verified":
            raise not_found("clinic not found")
        docs = conn.execute("SELECT id, name, specialty FROM doctors WHERE clinic_id=%s AND active AND verification='verified' ORDER BY name", (clinic_id,)).fetchall()
        sched = conn.execute("SELECT doctor_id, weekday FROM doctor_schedules WHERE clinic_id=%s GROUP BY doctor_id, weekday", (clinic_id,)).fetchall()
    days: dict[str, list[int]] = {}
    for s in sched:
        days.setdefault(str(s["doctor_id"]), []).append(s["weekday"])
    return {"id": str(c["id"]), "name": c["name"], "city": c["city"], "address": c["address"], "phone": c["phone"],
            "config": public_view(cfg_of(c)),
            "doctors": [{**d, "id": str(d["id"]), "weekdays": sorted(days.get(str(d["id"]), []))} for d in docs]}


@router.get("/clinics/{clinic_id}/doctors/{doctor_id}/slots")
def slots(clinic_id: str, doctor_id: str, day: date):
    with tx() as conn:
        c = load_clinic(conn, clinic_id)
        if c["status"] != "verified":
            raise not_found("clinic not found")
        cfg = cfg_of(c)
        if not conn.execute("SELECT 1 FROM doctors WHERE id=%s AND clinic_id=%s", (doctor_id, clinic_id)).fetchone():
            raise not_found("doctor not found")
        today = local_today(cfg)
        if day < today:
            raise bad("pick today or a later date")
        return {"day": str(day), "slots": slots_for(conn, cfg, doctor_id, day, now_utc())}


@router.get("/board/{clinic_id}")
def board(clinic_id: str, response: Response):
    """Waiting-room screen: tokens only, never names."""
    response.headers["Cache-Control"] = "no-store"
    with tx() as conn:
        c = load_clinic(conn, clinic_id)
        if c["status"] != "verified":
            raise not_found("clinic not found")
        cfg = cfg_of(c)
        rows = conn.execute("SELECT * FROM public_board(%s, %s)", (clinic_id, local_today(cfg))).fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        d = out.setdefault(str(r["doctor_id"]), {"doctor": r["doctor_name"], "now": None, "next": []})
        if r["status"] == "in_consult":
            d["now"] = r["token"]
        elif len(d["next"]) < 5:
            d["next"].append(r["token"])
    return {"clinic": c["name"], "doctors": list(out.values())}
