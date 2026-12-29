"""Invoices, UPI QR, online (test-gateway) payment, idempotent webhook, receipts, refunds and bills."""
import json

import psycopg
import pytest

from app import db
from app.db import Claims
from app.security import sign
from tests.conftest import today_ist


def setup(api, cl, pat, slot="09:30"):
    a = api.post("/bookings", pat[0], json={"clinic_id": cl["clinic_id"], "doctor_id": cl["doctor_id"], "day": str(today_ist()), "slot_start": slot,
                                            "visit_type": "new", "consent": True}).json()
    inv = api.post("/invoices", cl["desk"], json={"appointment_id": a["id"]}).json()
    return a, inv


def test_invoice_from_fee_list_and_custom_items(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    a, inv = setup(api, cl, new_patient())
    assert inv["total"] == 300 and inv["status"] == "unpaid" and inv["number"].startswith("INV-") and inv["items"][0]["name"] == "Consultation"
    api.post("/invoices", cl["desk"], expect=409, json={"appointment_id": a["id"]})                # one invoice per appointment
    walk = api.post("/reception/bookings", cl["desk"], json={"doctor_id": cl["doctor_id"], "patient": {"name": "Walk In"}, "kind": "walkin", "visit_type": "new"}).json()
    custom = api.post("/invoices", cl["desk"], json={"appointment_id": walk["id"], "items": [{"name": "Consultation", "qty": 1, "price": 300}, {"name": "Dressing", "qty": 2, "price": 75.5}]}).json()
    assert custom["total"] == 451.0 and custom["number"] != inv["number"]
    api.post("/invoices", cl["desk"], expect=422, json={"appointment_id": walk["id"], "items": [{"name": "Bad", "qty": 1, "price": -5}]})


def test_reception_payment_marks_paid_once_with_receipt(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    _, inv = setup(api, cl, new_patient())
    api.post(f"/invoices/{inv['id']}/payments", cl["desk"], expect=400, json={"method": "cash", "amount": 999})        # more than due
    api.post(f"/invoices/{inv['id']}/payments", cl["desk"], expect=400, json={"method": "bitcoin", "amount": 100})
    r = api.post(f"/invoices/{inv['id']}/payments", cl["desk"], json={"method": "upi_qr", "amount": 100, "reference": "UTR123"}).json()
    assert r["invoice_status"] == "unpaid"                                                                          # part payment
    r = api.post(f"/invoices/{inv['id']}/payments", cl["desk"], json={"method": "cash", "amount": 200}).json()
    assert r["invoice_status"] == "paid" and r["receipt_no"].startswith("RCT-")
    api.post(f"/invoices/{inv['id']}/payments", cl["desk"], expect=409, json={"method": "cash", "amount": 1})        # already paid
    ledger = api.get("/invoices", cl["desk"], params={"status": "paid"}).json()
    assert ledger["collected"] == 300 and ledger["items"][0]["patient_name"] and ledger["items"][0]["methods"] == "cash, upi_qr"
    api.post(f"/invoices/{inv['id']}/void", cl["desk"], expect=409)


def test_qr_and_bill_pdf_for_staff_and_patient(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    pat = new_patient()
    _, inv = setup(api, cl, pat)
    for tok in (cl["desk"], pat[0]):
        r = api.get(f"/invoices/{inv['id']}/qr.png", tok)
        assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
        pdf = api.get(f"/invoices/{inv['id']}/bill.pdf", tok)
        assert pdf.content[:5] == b"%PDF-" and pdf.headers["content-type"] == "application/pdf"
    assert api.get(f"/invoices/{inv['id']}/bill.pdf", cl["desk"], params={"format": "thermal"}).content[:5] == b"%PDF-"
    detail = api.get(f"/invoices/{inv['id']}", pat[0]).json()
    assert detail["upi_uri"].startswith("upi://pay?pa=clinic%40upi") and "am=300.00" in detail["upi_uri"] and detail["amount_due"] == 300
    api.post(f"/invoices/{inv['id']}/payments", cl["desk"], json={"method": "cash", "amount": 300})
    api.get(f"/invoices/{inv['id']}/qr.png", cl["desk"], expect=409)                                                 # nothing to scan once paid
    api.get(f"/invoices/{inv['id']}/bill.pdf", None, expect=403)


def test_online_payment_test_gateway_and_idempotent_webhook(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    pat = new_patient()
    _, inv = setup(api, cl, pat)
    order = api.post(f"/invoices/{inv['id']}/pay-online", pat[0]).json()
    assert order["mode"] == "test" and order["amount"] == 300
    # a forged webhook is rejected
    body = json.dumps({"event": "payment.captured", "clinic_id": cl["clinic_id"], "order_ref": order["order_ref"], "amount": 300}).encode()
    api.post("/webhooks/gateway", expect=401, content=body, headers={"X-Signature": "deadbeef"})
    api.post("/webhooks/gateway", expect=401, content=body)
    assert api.get(f"/invoices/{inv['id']}", pat[0]).json()["status"] == "unpaid"
    # the genuine one marks it paid exactly once, a repeat is ignored
    r1 = api.post("/webhooks/gateway", content=body, headers={"X-Signature": sign(body)}).json()
    r2 = api.post("/webhooks/gateway", content=body, headers={"X-Signature": sign(body)}).json()
    assert r1["invoice_status"] == "paid" and r1["receipt_no"] and r2 == {"duplicate": True}
    detail = api.get(f"/invoices/{inv['id']}", pat[0]).json()
    assert detail["status"] == "paid" and detail["receipt_no"] == r1["receipt_no"] and len(detail["payments"]) == 1 and detail["net_paid"] == 300
    api.post(f"/invoices/{inv['id']}/pay-online", pat[0], expect=409)                                                # nothing left to pay


def test_webhook_amount_mismatch_fails_the_payment(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    pat = new_patient()
    _, inv = setup(api, cl, pat)
    order = api.post(f"/invoices/{inv['id']}/pay-online", pat[0]).json()
    body = json.dumps({"event": "payment.captured", "clinic_id": cl["clinic_id"], "order_ref": order["order_ref"], "amount": 1}).encode()
    assert api.post("/webhooks/gateway", content=body, headers={"X-Signature": sign(body)}).json() == {"failed": "amount mismatch"}
    d = api.get(f"/invoices/{inv['id']}", pat[0]).json()
    assert d["status"] == "unpaid" and d["payments"][0]["status"] == "failed"


def test_simulated_gateway_for_the_showcase(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    pat, other = new_patient(), new_patient("Other")
    _, inv = setup(api, cl, pat)
    order = api.post(f"/invoices/{inv['id']}/pay-online", pat[0]).json()
    api.post("/dev/gateway/simulate", other[0], expect=404, json={"order_ref": order["order_ref"]})                 # someone else's order
    r = api.post("/dev/gateway/simulate", pat[0], json={"order_ref": order["order_ref"]}).json()
    assert r["invoice_status"] == "paid"
    mine = api.get("/me/invoices", pat[0]).json()
    assert mine[0]["status"] == "paid" and mine[0]["receipt_no"]


def test_paid_invoice_is_immutable_and_refund_is_a_new_entry(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    _, inv = setup(api, cl, new_patient())
    api.post(f"/invoices/{inv['id']}/payments", cl["desk"], json={"method": "cash", "amount": 300})
    api.post(f"/invoices/{inv['id']}/refund", cl["desk"], expect=403, json={"amount": 100, "reason": "wrong item"})   # only the owner
    api.post(f"/invoices/{inv['id']}/refund", cl["owner"], expect=400, json={"amount": 999, "reason": "too much"})
    api.post(f"/invoices/{inv['id']}/refund", cl["owner"], json={"amount": 100, "reason": "wrong item"})
    d = api.get(f"/invoices/{inv['id']}", cl["owner"]).json()
    assert d["status"] == "paid" and d["net_paid"] == 200 and [p["kind"] for p in d["payments"]] == ["payment", "refund"]
    for sql in ("UPDATE invoices SET total = 1 WHERE id = %s", "UPDATE invoices SET status = 'unpaid' WHERE id = %s", "UPDATE invoices SET items = '[]' WHERE id = %s"):
        with pytest.raises(psycopg.errors.RaiseException):
            with db.tx(Claims(None, cl["clinic_id"], "owner")) as c:
                c.execute(sql, (inv["id"],))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with db.tx(Claims(None, cl["clinic_id"], "owner")) as c:
            c.execute("DELETE FROM invoices WHERE id = %s", (inv["id"],))


def test_void_unpaid_and_numbers_never_repeat(api, make_clinic, new_patient, clock):
    cl = make_clinic()
    nums = []
    for i, slot in enumerate(["09:30", "09:40", "09:50"]):
        _, inv = setup(api, cl, new_patient(f"Pat {i}"), slot)
        nums.append(inv["number"])
        if i == 1:
            api.post(f"/invoices/{inv['id']}/void", cl["desk"])
    assert len(set(nums)) == 3 and nums == sorted(nums)
