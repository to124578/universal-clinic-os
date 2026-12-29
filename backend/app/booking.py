"""Booking, tokens and cancellation. The token is allocated AT BOOKING, inside the same transaction that takes the slot."""
from datetime import date, datetime, time, timedelta

from psycopg.errors import UniqueViolation

from . import eta as eta_mod, notify
from .errors import bad
from .templates import merged
from .util import at, fmt_token, local_today, now_utc


def clinic_cfg(clinic: dict) -> dict:
    return merged(clinic["template_key"], clinic["config"])


def slots_for(conn, cfg: dict, doctor_id, day: date, now: datetime | None = None) -> list[dict]:
    """All slots a doctor offers on `day` with a free flag. Past slots of today are not offered."""
    now = now or now_utc()
    step = cfg["booking"]["slot_minutes"]
    sched = conn.execute("SELECT start_time, end_time FROM doctor_schedules WHERE doctor_id=%s AND weekday=%s ORDER BY start_time",
                         (doctor_id, day.weekday())).fetchall()
    taken = {r["taken_slots"] for r in conn.execute("SELECT taken_slots(%s, %s)", (doctor_id, day)).fetchall()}
    out = []
    for s in sched:
        cur = datetime.combine(day, s["start_time"])
        end = datetime.combine(day, s["end_time"])
        while cur + timedelta(minutes=step) <= end:
            t = cur.time()
            if at(day, t, cfg) > now:
                out.append({"start": t.strftime("%H:%M"), "free": t not in taken})
            cur += timedelta(minutes=step)
    return out


def _next_token(conn, clinic_id, doctor_id, day, prefix: str, width: int) -> tuple[str, int]:
    row = conn.execute(
        "INSERT INTO counters (clinic_id, scope, value) VALUES (%s, %s, 1) "
        "ON CONFLICT (clinic_id, scope) DO UPDATE SET value = counters.value + 1 RETURNING value",
        (clinic_id, f"token:{doctor_id}:{day}:{prefix}")).fetchone()
    return fmt_token(prefix, row["value"], width), row["value"]


def book(conn, clinic: dict, cfg: dict, *, doctor_id, patient_id, day: date, slot_start: time | None, visit_type: str,
         kind: str = "booked", source: str = "online", priority: int = 0, priority_reason: str | None = None,
         now: datetime | None = None, enforce_window: bool = True) -> dict:
    now = now or now_utc()
    b = cfg["booking"]
    if visit_type not in cfg["visit_types"]:
        raise bad(f"visit type must be one of {', '.join(cfg['visit_types'])}")
    if kind == "walkin" and not b["allow_walkins"]:
        raise bad("this clinic does not take walk-ins", 409)
    if kind == "booked" and slot_start is None:
        raise bad("choose a slot")
    doc = conn.execute("SELECT id, active, verification FROM doctors WHERE id=%s", (doctor_id,)).fetchone()
    if not doc or not doc["active"]:
        raise bad("doctor not found", 404)
    if source == "online" and (doc["verification"] != "verified" or clinic["status"] != "verified"):
        raise bad("this clinic or doctor is not open for public booking yet", 409)
    today = local_today(cfg, now)
    if day < today or (enforce_window and day > today + timedelta(days=b["advance_days"])):
        raise bad(f"choose a date from today up to {b['advance_days']} days ahead")
    if kind == "walkin" and day != today:
        raise bad("walk-ins are for today only")
    if kind == "booked":
        valid = {s["start"] for s in slots_for(conn, cfg, doctor_id, day, now)}
        if slot_start.strftime("%H:%M") not in valid:
            raise bad("that slot is not offered (outside the doctor's hours or already past)", 409)
    dup = conn.execute("SELECT 1 FROM appointments WHERE doctor_id=%s AND day=%s AND patient_id=%s AND status IN ('booked','checked_in','in_consult')",
                       (doctor_id, day, patient_id)).fetchone()
    if dup:
        raise bad("this patient already has an active booking with this doctor that day", 409)
    t = cfg["token"]
    prefix = t["booked_prefix"] if kind == "booked" else t["walkin_prefix"]
    try:
        with conn.transaction():  # savepoint: a lost slot race rolls back the counter bump too, so no token gaps
            token, seq = _next_token(conn, clinic["id"], doctor_id, day, prefix, t["width"])
            row = conn.execute(
                """INSERT INTO appointments (clinic_id, doctor_id, patient_id, day, slot_start, kind, visit_type, token, token_seq,
                                             priority, priority_reason, source)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                (clinic["id"], doctor_id, patient_id, day, slot_start, kind, visit_type, token, seq, priority, priority_reason, source)).fetchone()
    except UniqueViolation:
        raise bad("that slot was just taken, please pick another", 409)
    return row


def finish_booking(conn, clinic: dict, cfg: dict, appt_id, now: datetime | None = None) -> dict:
    """Second step (run as the clinic's system role): estimate, then send the booking confirmation."""
    a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
    eta_mod.recompute(conn, clinic, cfg, a["doctor_id"], a["day"], now)
    a = conn.execute("SELECT * FROM appointments WHERE id=%s", (appt_id,)).fetchone()
    if a["eta"]:
        notify.enqueue(conn, clinic, cfg, a, "booked", {"eta": a["eta"], "window_start": a["window_start"], "window_end": a["window_end"]})
    return a


def cancel(conn, a: dict, reason: str | None) -> None:
    """Void the token (never renumber, never reuse) and free the slot."""
    conn.execute("UPDATE appointments SET status='cancelled', token_void=true, cancelled_at=%s, cancel_reason=%s, eta=NULL, window_start=NULL, window_end=NULL, ahead=NULL WHERE id=%s",
                 (now_utc(), reason, a["id"]))


def promote_waitlist(conn, clinic: dict, cfg: dict, cancelled: dict, now: datetime | None = None) -> dict | None:
    """Offer the freed slot to the first waiting patient; they get a NEW token. Everyone after the gap gets a new estimate."""
    if cancelled["slot_start"] is None:
        eta_mod.recompute(conn, clinic, cfg, cancelled["doctor_id"], cancelled["day"], now)
        return None
    w = conn.execute("SELECT * FROM waitlist WHERE doctor_id=%s AND day=%s AND status='waiting' ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED",
                     (cancelled["doctor_id"], cancelled["day"])).fetchone()
    promoted = None
    if w:
        try:
            row = book(conn, clinic, cfg, doctor_id=w["doctor_id"], patient_id=w["patient_id"], day=w["day"], slot_start=cancelled["slot_start"],
                       visit_type=w["visit_type"], kind="booked", source="waitlist", now=now)
            conn.execute("UPDATE waitlist SET status='promoted' WHERE id=%s", (w["id"],))
            promoted = row
        except Exception:  # noqa: BLE001  (slot already past, duplicate booking ...): leave them waiting
            promoted = None
    eta_mod.recompute(conn, clinic, cfg, cancelled["doctor_id"], cancelled["day"], now)
    if promoted:
        a = conn.execute("SELECT * FROM appointments WHERE id=%s", (promoted["id"],)).fetchone()
        notify.enqueue(conn, clinic, cfg, a, "promoted", {"eta": a["eta"], "window_start": a["window_start"], "window_end": a["window_end"]})
        return a
    return None
