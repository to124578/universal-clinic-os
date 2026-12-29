"""Notification outbox. Messages never contain clinical details. Unverified (sandbox) clinics only get 'suppressed' rows."""
import logging

import httpx

from .config import settings
from .util import hhmm, now_utc

log = logging.getLogger("clinic.notify")


def _body(clinic: dict, cfg: dict, a: dict, kind: str, e: dict | None) -> str:
    name, tok = clinic["name"], a["token"]
    if kind == "booked" and e:
        return (f"{name}: your token is {tok}. Expected around {hhmm(e['eta'], cfg)}; please arrive between "
                f"{hhmm(e['window_start'], cfg)} and {hhmm(e['window_end'], cfg)}. This is an estimate and may change.")
    if kind == "eta_update" and e:
        return f"{name}: update for token {tok}. New expected time about {hhmm(e['eta'], cfg)} (arrive {hhmm(e['window_start'], cfg)}-{hhmm(e['window_end'], cfg)})."
    if kind == "ahead" and e:
        n = e.get("n", e.get("ahead", 0))
        return f"{name}: token {tok}, {n} patient{'s' if n != 1 else ''} ahead of you. Please be ready." if n else f"{name}: token {tok}, you are next. Please be ready."
    if kind == "called":
        return f"{name}: token {tok}, please go to the doctor's room now."
    if kind == "cancelled":
        return f"{name}: token {tok} has been cancelled. We hope to see you again."
    if kind == "promoted" and e:
        return f"{name}: a slot opened up. Your new token is {tok}, expected around {hhmm(e['eta'], cfg)}."
    return f"{name}: update for token {tok}."


def enqueue(conn, clinic: dict, cfg: dict, appt: dict, kind: str, e: dict | None = None) -> None:
    phone = appt.get("phone")
    if phone is None and appt.get("patient_id"):
        r = conn.execute("SELECT phone FROM patients WHERE id=%s", (appt["patient_id"],)).fetchone()
        phone = r["phone"] if r else None
    status = "queued" if clinic["status"] == "verified" and phone else "suppressed"
    conn.execute(
        "INSERT INTO notifications (clinic_id, appointment_id, patient_id, to_phone, kind, body, status) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (clinic["id"], appt["id"], appt["patient_id"], phone, kind, _body(clinic, cfg, appt, kind, e), status))


def _send(phone: str, body: str) -> None:
    s = settings()
    if s.whatsapp_token and s.whatsapp_phone_id:  # WhatsApp Cloud API (needs an approved template in production)
        r = httpx.post(f"https://graph.facebook.com/v20.0/{s.whatsapp_phone_id}/messages",
                       headers={"Authorization": f"Bearer {s.whatsapp_token}"}, timeout=10,
                       json={"messaging_product": "whatsapp", "to": phone, "type": "text", "text": {"body": body}})
        r.raise_for_status()
    else:  # demo mode: the message is visible in the Messages screen
        log.info("DEMO message to %s: %s", phone, body)


def dispatch(conn, clinic_id, limit: int = 50) -> int:
    rows = conn.execute("SELECT id, to_phone, body FROM notifications WHERE clinic_id=%s AND status='queued' ORDER BY created_at LIMIT %s",
                        (clinic_id, limit)).fetchall()
    for r in rows:
        try:
            _send(r["to_phone"], r["body"])
            conn.execute("UPDATE notifications SET status='sent', sent_at=%s WHERE id=%s", (now_utc(), r["id"]))
        except Exception as ex:  # noqa: BLE001
            conn.execute("UPDATE notifications SET status='failed', error=%s WHERE id=%s", (str(ex)[:200], r["id"]))
    return len(rows)
