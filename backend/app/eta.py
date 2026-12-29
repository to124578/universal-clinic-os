"""Queue engine: orders the waiting list and estimates when each patient will be called.

    ETA(i) = max(slot_time, now + time left in the current visit) + durations of the patients ahead + planned breaks
    window = ETA - margin ... ETA + margin

`compute_etas` is a pure function (easy to test). `recompute` applies it to one doctor-day in the database."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from . import notify
from .util import at, minutes, now_utc, tz_of


@dataclass
class Item:
    id: str
    kind: str
    slot_dt: Optional[datetime]
    created_at: datetime
    priority: int
    duration: float          # minutes


def order(items: list[Item]) -> list[Item]:
    # priority cases first, then by slot time (booked) or arrival into the system (walk-in)
    return sorted(items, key=lambda i: (-i.priority, i.slot_dt or i.created_at, i.created_at))


def _skip_breaks(start: datetime, dur: timedelta, breaks: list[tuple[datetime, datetime]]) -> datetime:
    for b0, b1 in sorted(breaks):
        if start < b1 and start + dur > b0:
            start = b1
    return start


def compute_etas(items: list[Item], now: datetime, remaining_current: float = 0.0, margin: float = 10.0,
                 breaks: list[tuple[datetime, datetime]] | None = None) -> dict[str, dict]:
    cursor = now + minutes(max(remaining_current, 0))
    out: dict[str, dict] = {}
    for n, it in enumerate(order(items)):
        start = max(cursor, it.slot_dt) if it.slot_dt else cursor
        dur = minutes(it.duration)
        start = _skip_breaks(max(start, now), dur, breaks or [])
        out[it.id] = {"eta": start, "ahead": n,
                      "window_start": max(start - minutes(margin), now), "window_end": start + minutes(margin)}
        cursor = start + dur
    return out


def durations(conn, doctor_id, cfg: dict) -> dict[str, float]:
    """Rolling median of the doctor's last 20 completed visits per visit type (needs 3+), else the template default."""
    res = {k: float(v["minutes"]) for k, v in cfg["visit_types"].items()}
    rows = conn.execute(
        """SELECT visit_type, percentile_cont(0.5) WITHIN GROUP (ORDER BY mins) AS med, count(*) AS n FROM (
             SELECT visit_type, extract(epoch FROM (ended_at - started_at)) / 60 AS mins,
                    row_number() OVER (PARTITION BY visit_type ORDER BY ended_at DESC) AS rn
             FROM appointments WHERE doctor_id = %s AND status = 'done' AND started_at IS NOT NULL AND ended_at IS NOT NULL) t
           WHERE rn <= 20 GROUP BY visit_type""", (doctor_id,)).fetchall()
    for r in rows:
        if r["n"] >= 3 and r["med"] and r["med"] > 0.5 and r["visit_type"] in res:
            res[r["visit_type"]] = float(r["med"])
    return res


def recompute(conn, clinic: dict, cfg: dict, doctor_id, day, now: datetime | None = None) -> None:
    """Recalculate ETAs for one doctor-day, store them, and queue only the messages that matter."""
    now = now or now_utc()
    dur = durations(conn, doctor_id, cfg)
    rows = conn.execute(
        """SELECT a.*, p.phone, p.name AS patient_name FROM appointments a JOIN patients p ON p.id = a.patient_id
           WHERE a.doctor_id = %s AND a.day = %s AND a.status IN ('booked','checked_in','in_consult')""", (doctor_id, day)).fetchall()
    remaining = 0.0
    items: list[Item] = []
    for r in rows:
        d = dur.get(r["visit_type"], 10.0)
        if r["status"] == "in_consult":
            elapsed = (now - r["started_at"]).total_seconds() / 60 if r["started_at"] else 0
            remaining = max(d - elapsed, 2.0)
        else:
            slot = at(day, r["slot_start"], cfg) if r["slot_start"] else None
            items.append(Item(str(r["id"]), r["kind"], slot, r["created_at"], r["priority"], d))
    q = cfg["queue"]
    breaks = []
    for b in q.get("breaks", []):
        h0, m0 = map(int, b["start"].split(":")); h1, m1 = map(int, b["end"].split(":"))
        from datetime import time as _t
        breaks.append((at(day, _t(h0, m0), cfg), at(day, _t(h1, m1), cfg)))
    res = compute_etas(items, now, remaining, q["window_margin_minutes"], breaks)
    by_id = {str(r["id"]): r for r in rows}
    threshold = timedelta(minutes=q["notify_change_minutes"])
    for aid, e in res.items():
        r = by_id[aid]
        conn.execute("UPDATE appointments SET eta=%s, window_start=%s, window_end=%s, ahead=%s WHERE id=%s",
                     (e["eta"], e["window_start"], e["window_end"], e["ahead"], aid))
        # messages: first estimate is part of the booking confirmation; later ones only if the change is big
        if r["last_notified_eta"] is None:
            conn.execute("UPDATE appointments SET last_notified_eta=%s WHERE id=%s", (e["eta"], aid))
        elif abs(e["eta"] - r["last_notified_eta"]) >= threshold and r["status"] != "in_consult":
            notify.enqueue(conn, clinic, cfg, r, "eta_update", e)
            conn.execute("UPDATE appointments SET last_notified_eta=%s WHERE id=%s", (e["eta"], aid))
        sent = list(r["alerts_sent"])
        for n in sorted(q.get("alert_ahead", []), reverse=True):
            if e["ahead"] <= n and n not in sent and r["status"] == "checked_in":
                notify.enqueue(conn, clinic, cfg, r, "ahead", {**e, "n": e["ahead"]})
                sent.append(n)
                break
        if len(sent) != len(r["alerts_sent"]):
            import json
            conn.execute("UPDATE appointments SET alerts_sent=%s WHERE id=%s", (json.dumps(sent), aid))
