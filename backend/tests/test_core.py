"""Core behaviour: tokens at booking, cancellation, queue, ETA, configuration, verification."""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest

from app import booking as bk, db, eta as E
from app.db import Claims
from app.util import now_utc
from tests.conftest import IST, today_ist


def book(api, tok, cl, slot, day=None, vt="new", expect=200):
    return api.post("/bookings", tok, expect=expect, json={"clinic_id": cl["clinic_id"], "doctor_id": cl["doctor_id"], "day": str(day or today_ist()),
                                                           "slot_start": slot, "visit_type": vt, "consent": True})


# ---------------- ETA maths (pure) ----------------
def test_eta_formula():
    now = datetime(2026, 12, 19, 9, 0, tzinfo=IST)
    items = [E.Item("a", "booked", now + timedelta(minutes=0), now, 0, 10), E.Item("b", "booked", now + timedelta(minutes=10), now, 0, 10),
             E.Item("c", "walkin", None, now + timedelta(minutes=30), 0, 10)]
    r = E.compute_etas(items, now, remaining_current=5, margin=10)
    assert r["a"]["eta"] == now + timedelta(minutes=5)          # waits for the visit in progress
    assert r["b"]["eta"] == now + timedelta(minutes=15)         # after a (5+10)
    assert r["c"]["eta"] == now + timedelta(minutes=25)
    assert r["c"]["ahead"] == 2
    assert r["c"]["window_end"] - r["c"]["eta"] == timedelta(minutes=10)


def test_eta_waits_for_slot_and_priority_and_breaks():
    now = datetime(2026, 12, 19, 9, 0, tzinfo=IST)
    late = E.Item("late", "booked", now + timedelta(minutes=60), now, 0, 10)
    urgent = E.Item("urgent", "walkin", None, now + timedelta(minutes=1), 2, 10)
    r = E.compute_etas([late, urgent], now)
    assert r["urgent"]["ahead"] == 0 and r["late"]["eta"] == now + timedelta(minutes=60)   # never earlier than its slot
    brk = (now + timedelta(minutes=5), now + timedelta(minutes=30))
    r = E.compute_etas([E.Item("x", "booked", now + timedelta(minutes=2), now, 0, 10)], now, breaks=[brk])
    assert r["x"]["eta"] == now + timedelta(minutes=30)         # pushed past the break


# ---------------- booking ----------------
def test_token_and_window_issued_at_booking(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    p1, p2 = new_patient("Asha"), new_patient("Ben")
    a = book(api, p1[0], cl, "09:10").json()
    b = book(api, p2[0], cl, "09:20").json()
    assert a["token"] == "G-001" and b["token"] == "G-002"
    assert a["eta"] and a["window_start"] and a["window_end"] and a["ahead"] == 0 and b["ahead"] == 1
    assert a["window_start"] < a["eta"] < a["window_end"]
    mine = api.get("/me/appointments", p1[0]).json()
    assert len(mine) == 1 and mine[0]["token"] == "G-001"


def test_slot_cannot_be_double_booked_and_past_slots_rejected(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    book(api, new_patient()[0], cl, "09:30")
    r = book(api, new_patient("Other")[0], cl, "09:30", expect=409)
    assert "taken" in r.json()["detail"]
    clock.advance(120)                                            # 11:00
    book(api, new_patient("Late")[0], cl, "10:00", expect=409)   # past
    book(api, new_patient("Edge")[0], cl, "13:00", expect=409)   # outside hours
    book(api, new_patient("Far")[0], cl, "11:10", day=today_ist() + timedelta(days=60), expect=400)
    s = api.get(f"/public/clinics/{cl['clinic_id']}/doctors/{cl['doctor_id']}/slots", params={"day": str(today_ist())}).json()["slots"]
    assert all(x["start"] > "11:00" for x in s)


def test_concurrent_booking_no_duplicates(make_clinic, api, clock):
    """Many patients race for ONE slot and for different slots: exactly one winner, tokens never repeat."""
    cl = make_clinic()
    with db.tx(Claims(None, cl["clinic_id"], "system")) as c:
        clinic = c.execute("SELECT * FROM clinics WHERE id=%s", (cl["clinic_id"],)).fetchone()
    cfg = bk.clinic_cfg(clinic)
    n = 40
    pats = []
    with db.tx(Claims(None, cl["clinic_id"], "system")) as c:
        for i in range(n):
            pats.append(c.execute("INSERT INTO patients (clinic_id, name) VALUES (%s,%s) RETURNING id", (cl["clinic_id"], f"P{i}")).fetchone()["id"])
    day = today_ist()
    from datetime import time
    results = []
    lock = threading.Lock()

    def go(i):
        slot = time(9, 10) if i < 20 else (datetime(2026, 1, 1, 9, 20) + timedelta(minutes=10 * (i - 20))).time()
        try:
            with db.tx(Claims(None, cl["clinic_id"], "system")) as c:
                a = bk.book(c, clinic, cfg, doctor_id=cl["doctor_id"], patient_id=pats[i], day=day, slot_start=slot, visit_type="new", source="reception", now=now_utc())
            with lock:
                results.append(("ok", slot, a["token"]))
        except Exception as e:  # noqa: BLE001
            with lock:
                results.append(("fail", slot, str(getattr(e, "detail", e))))

    with ThreadPoolExecutor(max_workers=16) as ex:
        list(ex.map(go, range(n)))
    ok = [r for r in results if r[0] == "ok"]
    same = [r for r in ok if r[1].hour == 9 and r[1].minute == 10]
    assert len(same) == 1, "exactly one booking may win the contested slot"
    tokens = [r[2] for r in ok]
    assert len(tokens) == len(set(tokens)), "duplicate token issued"
    seqs = sorted(int(t.split("-")[1]) for t in tokens)
    assert seqs == list(range(1, len(seqs) + 1)), "token numbers must have no gaps even when bookings lose a race"


def test_cancel_voids_token_never_reuses_and_waitlist_gets_slot(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    pa, pb, pc = new_patient("Asha"), new_patient("Ben"), new_patient("Chitra")
    a = book(api, pa[0], cl, "10:00").json()
    assert a["token"] == "G-001"
    api.post("/waitlist", pb[0], json={"clinic_id": cl["clinic_id"], "doctor_id": cl["doctor_id"], "day": str(today_ist()), "visit_type": "new"})
    r = api.post(f"/bookings/{a['id']}/cancel", pa[0]).json()
    assert r["cancelled"] and r["slot_reassigned"]
    mine = api.get("/me/appointments", pa[0]).json()[0]
    assert mine["status"] == "cancelled" and mine["token_void"] is True and mine["eta"] is None
    b = api.get("/me/appointments", pb[0]).json()[0]
    assert b["status"] == "booked" and b["slot_start"] == "10:00" and b["token"] == "G-002"      # new token, G-001 not reused
    c = book(api, pc[0], cl, "10:10").json()
    assert c["token"] == "G-003"
    api.post(f"/bookings/{a['id']}/cancel", pa[0], expect=409)                                      # cannot cancel twice


def test_cancel_cutoff(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    p = new_patient()
    a = book(api, p[0], cl, "09:20").json()
    r = api.post(f"/bookings/{a['id']}/cancel", p[0], expect=409)
    assert "closes" in r.json()["detail"]                        # within 30 min of the slot


def test_later_patients_get_new_estimates_after_cancel(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    pa, pb = new_patient("Anil"), new_patient("Bela")
    book(api, pa[0], cl, "10:00")
    b = book(api, pb[0], cl, "10:10").json()
    first_eta = b["eta"]
    a_id = api.get("/me/appointments", pa[0]).json()[0]["id"]
    api.post(f"/bookings/{a_id}/cancel", pa[0])
    b2 = api.get("/me/appointments", pb[0]).json()[0]
    assert b2["ahead"] == 0 and b2["eta"] is not None and first_eta is not None


# ---------------- queue ----------------
def test_queue_walkin_checkin_call_finish_and_eta_moves(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    d, desk = cl["doctor"], cl["desk"]
    w1 = api.post("/reception/bookings", desk, json={"doctor_id": cl["doctor_id"], "patient": {"name": "Walk One", "phone": "+919800000010"}, "kind": "walkin", "visit_type": "new"}).json()
    w2 = api.post("/reception/bookings", desk, json={"doctor_id": cl["doctor_id"], "patient": {"name": "Walk Two", "phone": "+919800000011"}, "kind": "walkin", "visit_type": "followup"}).json()
    assert w1["token"] == "W-001" and w2["token"] == "W-002"
    api.post(f"/appointments/{w1['id']}/checkin", desk)
    api.post(f"/appointments/{w2['id']}/checkin", desk)
    api.post(f"/appointments/{w1['id']}/checkin", desk, expect=409)
    emergency = api.post("/reception/bookings", desk, json={"doctor_id": cl["doctor_id"], "patient": {"name": "Urgent"}, "kind": "walkin", "visit_type": "new", "priority": 2, "priority_reason": "chest pain"}).json()
    api.post(f"/appointments/{emergency['id']}/checkin", desk)
    called = api.post(f"/queue/call-next?doctor_id={cl['doctor_id']}", d).json()
    assert called["id"] == emergency["id"] and called["status"] == "in_consult"           # priority first
    api.post(f"/queue/call-next?doctor_id={cl['doctor_id']}", d, expect=409)                # one at a time
    clock.advance(20)                                                                       # a long visit
    api.post(f"/appointments/{emergency['id']}/finish", d)
    nxt = api.post(f"/queue/call-next?doctor_id={cl['doctor_id']}", d).json()
    assert nxt["id"] == w1["id"]
    q = api.get("/queue", d).json()
    assert q["counts"]["done"] == 1 and q["counts"]["in_consult"] == 1 and q["counts"]["checked_in"] == 1
    w2_row = next(x for x in q["items"] if x["id"] == w2["id"])
    assert w2_row["ahead"] == 0                                                              # now next in line
    api.post(f"/appointments/{w2['id']}/no-show", desk)
    assert api.get("/queue", d).json()["counts"]["no_show"] == 1


def test_doctor_only_sees_and_calls_own_queue(api, make_clinic):
    a, b = make_clinic(), make_clinic()
    api.post(f"/queue/call-next?doctor_id={b['doctor_id']}", a["doctor"], expect=403)
    assert api.get("/queue", a["doctor"]).status_code == 200


def test_measured_durations_replace_template_defaults(api, make_clinic, clock):
    cl = make_clinic()
    desk, d = cl["desk"], cl["doctor"]
    for i in range(4):                                    # four 20-minute visits
        w = api.post("/reception/bookings", desk, json={"doctor_id": cl["doctor_id"], "patient": {"name": f"P{i}"}, "kind": "walkin", "visit_type": "new"}).json()
        api.post(f"/appointments/{w['id']}/checkin", desk)
        api.post(f"/queue/call-next?doctor_id={cl['doctor_id']}", d)
        clock.advance(20)
        api.post(f"/appointments/{w['id']}/finish", d)
    with db.tx(Claims(None, cl["clinic_id"], "system")) as c:
        cfg = bk.clinic_cfg(c.execute("SELECT * FROM clinics WHERE id=%s", (cl["clinic_id"],)).fetchone())
        dur = E.durations(c, cl["doctor_id"], cfg)
    assert dur["new"] == pytest.approx(20, abs=0.1) and dur["followup"] == 8           # median learned; untouched type keeps default


# ---------------- configuration: universal by data ----------------
@pytest.mark.parametrize("template,prefix,fields,walkin_ok", [("general_opd", "G", {"complaint", "vitals", "diagnosis", "advice"}, True),
                                                               ("physiotherapy", "P", {"complaint", "pain_score", "range_of_motion", "plan"}, False)])
def test_same_journey_for_every_clinic_type(api, make_clinic, new_patient, clock, template, prefix, fields, walkin_ok):
    cl = make_clinic(template)
    pat = new_patient()
    vt = "new" if template == "general_opd" else "assessment"
    a = book(api, pat[0], cl, "09:30", vt=vt).json()
    assert a["token"] == f"{prefix}-001"
    r = api.post("/reception/bookings", cl["desk"], expect=200 if walkin_ok else 409, json={"doctor_id": cl["doctor_id"], "patient": {"name": "Walker"}, "kind": "walkin", "visit_type": vt})
    clock.advance(30)
    api.post(f"/appointments/{a['id']}/checkin", cl["desk"])
    api.post(f"/queue/call-next?doctor_id={cl['doctor_id']}", cl["doctor"])
    enc = api.get(f"/appointments/{a['id']}/encounter", cl["doctor"]).json()
    assert {f["key"] for f in enc["fields"]} == fields                                    # fields come from the template
    body = {"complaint": "Knee pain"}
    if "pain_score" in fields:
        body["pain_score"] = "6"
    api.put(f"/appointments/{a['id']}/encounter", cl["doctor"], json={"data": body})
    api.put(f"/appointments/{a['id']}/encounter", cl["doctor"], expect=400, json={"data": {"not_a_field": "x"}})
    rx = api.post(f"/appointments/{a['id']}/prescription", cl["doctor"], json={"items": [{"name": "Item one", "detail": "as advised"}]}).json()
    assert rx["doc_type"] == ("prescription" if template == "general_opd" else "exercise_plan")
    docs = api.get("/me/prescriptions", pat[0]).json()
    assert len(docs) == 1 and docs[0]["doc_type"] == rx["doc_type"]


def test_config_overrides_validated_and_applied(api, make_clinic, new_patient, clock):
    cl = make_clinic(verify=False)
    api.put("/clinic", cl["owner"], expect=400, json={"config": {"booking": {"slot_minutes": 2}}})
    api.put("/clinic", cl["owner"], expect=200, json={"config": {"token": {"booked_prefix": "Z"}, "booking": {"slot_minutes": 20}}})
    info = api.get("/clinic", cl["owner"]).json()
    assert info["config"]["token"]["booked_prefix"] == "Z" and info["config"]["booking"]["slot_minutes"] == 20
    assert info["config"]["token"]["walkin_prefix"] == "W"                                # untouched values stay from the template


# ---------------- verification / sandbox ----------------
def test_unverified_clinic_is_hidden_and_closed_to_public(api, make_clinic, new_patient, reviewer, clock):
    cl = make_clinic(verify=False)
    ids = [c["id"] for c in api.get("/public/clinics").json()]
    assert cl["clinic_id"] not in ids
    api.get(f"/public/clinics/{cl['clinic_id']}", expect=404)
    pat = new_patient()
    book(api, pat[0], cl, "09:30", expect=404)                                          # the clinic is invisible to patients
    w = api.post("/reception/bookings", cl["desk"], json={"doctor_id": cl["doctor_id"], "patient": {"name": "Dummy", "phone": "+919800000099"}, "kind": "walkin", "visit_type": "new"}).json()
    assert w["token"] == "W-001"                                                         # sandbox: staff can practise
    msgs = api.get("/notifications", cl["desk"]).json()
    assert msgs and all(m["status"] == "suppressed" for m in msgs)                      # no real patient is messaged
    api.post("/clinic/submit", cl["owner"])
    api.post(f"/admin/clinics/{cl['clinic_id']}/decision", reviewer, expect=409, json={"action": "verify"})   # needs a verified doctor
    api.post(f"/admin/doctors/{cl['doctor_id']}/verify", reviewer, json={"decision": "verified"})
    api.post(f"/admin/clinics/{cl['clinic_id']}/decision", reviewer, expect=400, json={"action": "reject"})   # reason required
    api.post(f"/admin/clinics/{cl['clinic_id']}/decision", reviewer, json={"action": "verify"})
    assert cl["clinic_id"] in [c["id"] for c in api.get("/public/clinics").json()]
    book(api, pat[0], cl, "09:30")
    api.post(f"/admin/clinics/{cl['clinic_id']}/decision", reviewer, json={"action": "suspend", "note": "licence check"})
    assert cl["clinic_id"] not in [c["id"] for c in api.get("/public/clinics").json()]


def test_only_reviewer_can_verify(api, make_clinic):
    cl = make_clinic(verify=False)
    api.post(f"/admin/clinics/{cl['clinic_id']}/decision", cl["owner"], expect=403, json={"action": "verify"})
    api.post(f"/admin/doctors/{cl['doctor_id']}/verify", cl["owner"], expect=403, json={"decision": "verified"})
    api.post("/clinic/submit", cl["owner"])
    api.put("/clinic", cl["owner"], expect=409, json={"name": "Renamed while in review"})


def test_registration_numbers_are_stored_masked(make_clinic):
    cl = make_clinic()
    with db.tx(Claims(None, cl["clinic_id"], "system")) as c:
        d = c.execute("SELECT reg_no_masked FROM doctors WHERE id=%s", (cl["doctor_id"],)).fetchone()
        k = c.execute("SELECT reg_ref_masked FROM clinics WHERE id=%s", (cl["clinic_id"],)).fetchone()
    assert d["reg_no_masked"].endswith("899") and "UKMC" not in d["reg_no_masked"] and k["reg_ref_masked"].endswith("456")


# ---------------- notifications and scheduler ----------------
def test_messages_have_no_clinical_details_and_tick_sends_them(api, make_clinic, new_patient, clock):
    from app.routers.jobs import run_tick
    cl = make_clinic()
    p = new_patient("Asha", "+919800000555")
    a = book(api, p[0], cl, "10:00").json()
    msgs = api.get("/notifications", cl["desk"]).json()
    booked = [m for m in msgs if m["kind"] == "booked"]
    assert booked and "G-001" in booked[0]["body"] and booked[0]["status"] == "queued" and booked[0]["to_phone"] == "+919800000555"
    api.post(f"/appointments/{a['id']}/checkin", cl["desk"])
    api.post(f"/queue/call-next?doctor_id={cl['doctor_id']}", cl["doctor"])
    api.put(f"/appointments/{a['id']}/encounter", cl["doctor"], json={"data": {"diagnosis": "SECRET-DIAGNOSIS"}})
    stats = run_tick(clock.now())
    assert stats["messages"] >= 1
    after = api.get("/notifications", cl["desk"]).json()
    assert all("SECRET-DIAGNOSIS" not in m["body"] for m in after)
    assert any(m["status"] == "sent" for m in after)


def test_tick_marks_no_shows_and_updates_estimates(api, make_clinic, new_patient, clock):
    from app.routers.jobs import run_tick
    cl = make_clinic()
    a = book(api, new_patient("Gone")[0], cl, "09:30").json()
    b = book(api, new_patient("Here")[0], cl, "09:40").json()
    clock.advance(65)                                                      # 10:05: 'Gone' (09:30) is past its 30-min grace, 'Here' (09:40) is not
    stats = run_tick(clock.now())
    assert stats["no_shows"] >= 1
    q = api.get("/queue", cl["desk"]).json()["items"]
    assert next(x for x in q if x["id"] == a["id"])["status"] == "no_show"
    assert next(x for x in q if x["id"] == b["id"])["status"] == "booked"  # within the grace window


def test_tick_requires_secret(api):
    api.post("/jobs/tick", expect=403)
    api.post("/jobs/tick", headers={"X-Cron-Secret": "dev-cron-secret"}, expect=200)


def test_waiting_room_board_shows_tokens_not_names(api, make_clinic, clock):
    cl = make_clinic()
    w = api.post("/reception/bookings", cl["desk"], json={"doctor_id": cl["doctor_id"], "patient": {"name": "Private Person"}, "kind": "walkin", "visit_type": "new"}).json()
    api.post(f"/appointments/{w['id']}/checkin", cl["desk"])
    b = api.get(f"/public/board/{cl['clinic_id']}").json()
    assert b["doctors"][0]["next"] == ["W-001"] and "Private" not in str(b)
