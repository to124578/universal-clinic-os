"""Scheduler tick. Call it from Supabase Cron or a GitHub Actions schedule (free); it also catches up anything missed while a free host slept."""
from fastapi import APIRouter, Header

from .. import eta as eta_mod, notify
from ..booking import clinic_cfg
from ..config import settings
from ..db import tx
from ..deps import system_for
from ..errors import forbidden
from ..util import at, local_today, minutes, now_utc

router = APIRouter(prefix="/jobs", tags=["scheduler"])


def run_tick(now=None) -> dict:
    now = now or now_utc()
    stats = {"clinics": 0, "no_shows": 0, "recomputed": 0, "messages": 0}
    with tx(db_role="app_jobs") as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM clinics WHERE status='verified'").fetchall()]
    for cid in ids:
        stats["clinics"] += 1
        with tx(system_for(cid)) as conn:
            clinic = conn.execute("SELECT * FROM clinics WHERE id=%s", (cid,)).fetchone()
            cfg = clinic_cfg(clinic)
            today = local_today(cfg, now)
            grace = cfg["queue"]["grace_no_show_minutes"]
            # booked patients who never arrived, past their slot plus the grace time
            for a in conn.execute("SELECT * FROM appointments WHERE day=%s AND status='booked' AND slot_start IS NOT NULL", (today,)).fetchall():
                if now > at(today, a["slot_start"], cfg) + minutes(grace):
                    conn.execute("UPDATE appointments SET status='no_show' WHERE id=%s", (a["id"],))
                    stats["no_shows"] += 1
            for d in conn.execute("SELECT DISTINCT doctor_id FROM appointments WHERE day=%s AND status IN ('booked','checked_in','in_consult')", (today,)).fetchall():
                eta_mod.recompute(conn, clinic, cfg, d["doctor_id"], today, now)
                stats["recomputed"] += 1
            stats["messages"] += notify.dispatch(conn, cid)
    return stats


@router.post("/tick")
def tick(x_cron_secret: str = Header(default="")):
    if x_cron_secret != settings().cron_secret:
        raise forbidden("bad cron secret")
    return run_tick()
