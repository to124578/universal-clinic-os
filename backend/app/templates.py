"""Clinic templates. A clinic is *configured*, never customised in code: it picks a template and stores only its
overrides. All behaviour in the app reads from the merged config, which is how a second clinic type needs no code."""
import copy
from typing import Any

GENERAL_OPD = {
    "label": "General OPD",
    "timezone": "Asia/Kolkata",
    "booking": {"slot_minutes": 10, "allow_walkins": True, "allow_online": True, "advance_days": 14, "cancel_cutoff_minutes": 30},
    "visit_types": {"new": {"label": "New visit", "minutes": 12}, "followup": {"label": "Follow-up", "minutes": 8}},
    "token": {"booked_prefix": "G", "walkin_prefix": "W", "width": 3},
    "queue": {"window_margin_minutes": 10, "notify_change_minutes": 10, "alert_ahead": [5, 2], "grace_no_show_minutes": 30, "breaks": []},
    "encounter_fields": [
        {"key": "complaint", "label": "Complaint", "type": "text"},
        {"key": "vitals", "label": "Vitals", "type": "text"},
        {"key": "diagnosis", "label": "Diagnosis", "type": "text"},
        {"key": "advice", "label": "Advice", "type": "text"},
    ],
    "document": {"type": "prescription", "label": "Prescription"},
    "fees": [{"name": "Consultation", "amount": 300}],
}

PHYSIOTHERAPY = {
    "label": "Physiotherapy",
    "timezone": "Asia/Kolkata",
    "booking": {"slot_minutes": 30, "allow_walkins": False, "allow_online": True, "advance_days": 30, "cancel_cutoff_minutes": 120},
    "visit_types": {"assessment": {"label": "Assessment", "minutes": 45}, "session": {"label": "Session", "minutes": 30}},
    "token": {"booked_prefix": "P", "walkin_prefix": "P", "width": 3},
    "queue": {"window_margin_minutes": 10, "notify_change_minutes": 10, "alert_ahead": [2], "grace_no_show_minutes": 20, "breaks": []},
    "encounter_fields": [
        {"key": "complaint", "label": "Complaint", "type": "text"},
        {"key": "pain_score", "label": "Pain score (0-10)", "type": "number"},
        {"key": "range_of_motion", "label": "Range of motion", "type": "text"},
        {"key": "plan", "label": "Plan", "type": "text"},
    ],
    "document": {"type": "exercise_plan", "label": "Exercise plan"},
    "fees": [{"name": "Session", "amount": 600}],
}

TEMPLATES: dict[str, dict] = {"general_opd": GENERAL_OPD, "physiotherapy": PHYSIOTHERAPY}


class ConfigError(ValueError):
    pass


def deep_merge(base: Any, over: Any) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        out = copy.deepcopy(base)
        for k, v in over.items():
            out[k] = deep_merge(base.get(k), v) if k in base else copy.deepcopy(v)
        return out
    return copy.deepcopy(over)


def merged(template_key: str, overrides: dict | None) -> dict:
    if template_key not in TEMPLATES:
        raise ConfigError(f"unknown template '{template_key}'")
    return deep_merge(TEMPLATES[template_key], overrides or {})


def validate(cfg: dict) -> dict:
    """Small schema check so a bad config is rejected with a clear message instead of failing at booking time."""
    def need(cond: bool, msg: str) -> None:
        if not cond:
            raise ConfigError(msg)
    b, q, t = cfg.get("booking", {}), cfg.get("queue", {}), cfg.get("token", {})
    need(isinstance(b.get("slot_minutes"), int) and 5 <= b["slot_minutes"] <= 240, "booking.slot_minutes must be 5..240")
    need(isinstance(b.get("advance_days"), int) and 0 <= b["advance_days"] <= 365, "booking.advance_days must be 0..365")
    vt = cfg.get("visit_types", {})
    need(isinstance(vt, dict) and vt, "visit_types needs at least one type")
    for k, v in vt.items():
        need(isinstance(v.get("minutes"), int) and 1 <= v["minutes"] <= 480, f"visit_types.{k}.minutes must be 1..480")
    need(isinstance(t.get("booked_prefix"), str) and 1 <= len(t["booked_prefix"]) <= 3, "token.booked_prefix must be 1-3 letters")
    need(isinstance(t.get("walkin_prefix"), str) and 1 <= len(t["walkin_prefix"]) <= 3, "token.walkin_prefix must be 1-3 letters")
    need(isinstance(q.get("window_margin_minutes"), int) and 0 <= q["window_margin_minutes"] <= 120, "queue.window_margin_minutes must be 0..120")
    need(isinstance(q.get("alert_ahead"), list), "queue.alert_ahead must be a list")
    for f in cfg.get("encounter_fields", []):
        need(f.get("key") and f.get("label") and f.get("type") in ("text", "number"), "encounter_fields need key, label, type text|number")
    for f in cfg.get("fees", []):
        need(f.get("name") and isinstance(f.get("amount"), (int, float)) and f["amount"] >= 0, "fees need name and amount >= 0")
    return cfg


def public_view(cfg: dict) -> dict:
    """What a patient's browser needs to know about a clinic."""
    return {k: cfg[k] for k in ("label", "timezone", "booking", "visit_types", "document", "fees") if k in cfg}
