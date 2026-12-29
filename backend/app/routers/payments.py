"""Billing and payments: invoices, UPI QR, online payment (gateway test mode), webhook, refunds, printable bills."""
import json
import uuid

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field

from .. import audit, billing
from ..config import settings
from ..db import Claims, tx
from ..deps import cfg_of, desk, load_clinic, optional_claims, owner_only, patient_only, staff, system_for
from ..errors import bad, forbidden, not_found
from ..security import check_signature, sign

router = APIRouter(tags=["billing"])


class ItemIn(BaseModel):
    name: str
    qty: float = 1
    price: float = Field(ge=0)


class InvoiceIn(BaseModel):
    patient_id: str | None = None
    appointment_id: str | None = None
    items: list[ItemIn] | None = None


class PayIn(BaseModel):
    method: str
    amount: float
    reference: str | None = None


class RefundIn(BaseModel):
    amount: float
    reason: str = Field(min_length=3, max_length=200)


class SimIn(BaseModel):
    order_ref: str


def _view(inv: dict, pays: list[dict] | None = None, extra: dict | None = None) -> dict:
    out = {**inv, "id": str(inv["id"]), "clinic_id": str(inv["clinic_id"]), "patient_id": str(inv["patient_id"]),
           "appointment_id": str(inv["appointment_id"]) if inv["appointment_id"] else None}
    out.pop("created_by", None)
    if pays is not None:
        out["payments"] = [{k: (str(v) if k in ("id", "invoice_id", "clinic_id") else v) for k, v in p.items() if k not in ("raw", "recorded_by")} for p in pays]
        paid = sum(float(p["amount"]) * (-1 if p["kind"] == "refund" else 1) for p in pays if p["status"] == "succeeded")
        out["net_paid"] = round(paid, 2)
        out["amount_due"] = round(max(float(inv["total"]) - paid, 0), 2) if inv["status"] == "unpaid" else 0
    return {**out, **(extra or {})}


@router.post("/invoices")
def create_invoice(b: InvoiceIn, c: Claims = Depends(desk)):
    with tx(c) as conn:
        clinic = load_clinic(conn, c.clinic_id)
        cfg = cfg_of(clinic)
        pid, aid = b.patient_id, b.appointment_id
        if aid:
            a = conn.execute("SELECT patient_id FROM appointments WHERE id=%s", (aid,)).fetchone()
            if not a:
                raise not_found("appointment not found")
            pid = str(a["patient_id"])
            if conn.execute("SELECT 1 FROM invoices WHERE appointment_id=%s AND status <> 'void'", (aid,)).fetchone():
                raise bad("this appointment already has an invoice", 409)
        if not pid or not conn.execute("SELECT 1 FROM patients WHERE id=%s", (pid,)).fetchone():
            raise bad("choose a patient or an appointment")
        items = [i.model_dump() for i in b.items] if b.items else [{"name": f["name"], "qty": 1, "price": f["amount"]} for f in cfg["fees"]]
        inv = billing.create_invoice(conn, clinic, patient_id=pid, appointment_id=aid, items=items, user_id=c.user_id)
        audit.log(conn, c, "invoice.created", "invoice", inv["id"])
    return _view(inv, [])


@router.get("/invoices")
def ledger(status: str | None = None, day: str | None = None, c: Claims = Depends(desk)):
    """Reception ledger: every bill with patient details and payment state."""
    with tx(c) as conn:
        rows = conn.execute(
            """SELECT i.*, p.name AS patient_name, p.phone AS patient_phone,
                      coalesce((SELECT sum(CASE WHEN kind='payment' THEN amount ELSE -amount END) FROM payments y WHERE y.invoice_id=i.id AND y.status='succeeded'),0) AS net_paid,
                      (SELECT string_agg(DISTINCT method, ', ') FROM payments y WHERE y.invoice_id=i.id AND y.status='succeeded' AND kind='payment') AS methods,
                      a.token
               FROM invoices i JOIN patients p ON p.id = i.patient_id LEFT JOIN appointments a ON a.id = i.appointment_id
               WHERE (%s::text IS NULL OR i.status = %s) AND (%s::date IS NULL OR i.created_at::date = %s::date)
               ORDER BY i.created_at DESC LIMIT 200""", (status, status, day, day)).fetchall()
    total_paid = sum(float(r["net_paid"]) for r in rows)
    return {"collected": round(total_paid, 2), "items": [{**_view(r), "patient_name": r["patient_name"], "patient_phone": r["patient_phone"],
                                                       "net_paid": float(r["net_paid"]), "methods": r["methods"], "token": r["token"]} for r in rows]}


@router.get("/me/invoices")
def my_invoices(c: Claims = Depends(patient_only)):
    with tx(c) as conn:
        rows = conn.execute("SELECT i.*, cl.name AS clinic_name FROM invoices i LEFT JOIN clinics cl ON cl.id = i.clinic_id ORDER BY i.created_at DESC LIMIT 100").fetchall()
    return [{**_view(r), "clinic_name": r["clinic_name"]} for r in rows]


def _load(conn, invoice_id):
    inv = conn.execute("SELECT * FROM invoices WHERE id=%s", (invoice_id,)).fetchone()
    if not inv:
        raise not_found("invoice not found")
    return inv


def _ctx(c: Claims, clinic_id: str | None) -> Claims:
    """Patients read through the invoice's own clinic; staff already carry theirs."""
    return c if c.role != "patient" else Claims(c.user_id, clinic_id, "patient")


def _claims_for_invoice(c: Claims, invoice_id: str) -> tuple[Claims, dict]:
    with tx(c) as conn:
        inv = _load(conn, invoice_id)
    return _ctx(c, str(inv["clinic_id"])), inv


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, c: Claims = Depends(optional_claims)):
    if c.role == "anon" or c.role == "reviewer":
        raise forbidden("sign in to view bills")
    cc, inv = _claims_for_invoice(c, invoice_id)
    with tx(cc) as conn:
        pays = conn.execute("SELECT id, invoice_id, kind, method, amount, status, provider_ref, created_at FROM payments WHERE invoice_id=%s ORDER BY created_at", (invoice_id,)).fetchall()
        clinic = load_clinic(conn, inv["clinic_id"])
    extra = {}
    if inv["status"] == "unpaid" and clinic.get("upi_vpa"):
        extra["upi_uri"] = billing.upi_uri(clinic["upi_vpa"], clinic["name"], inv["total"], f"Bill {inv['number']}", inv["number"])
    return _view(inv, pays, extra)


@router.get("/invoices/{invoice_id}/qr.png")
def invoice_qr(invoice_id: str, c: Claims = Depends(optional_claims)):
    if c.role in ("anon", "reviewer"):
        raise forbidden("sign in to view bills")
    cc, inv = _claims_for_invoice(c, invoice_id)
    if inv["status"] != "unpaid":
        raise bad(f"invoice is {inv['status']}", 409)
    with tx(cc) as conn:
        clinic = load_clinic(conn, inv["clinic_id"])
    if not clinic.get("upi_vpa"):
        raise bad("this clinic has not set a UPI address yet", 409)
    return Response(billing.qr_png(billing.upi_uri(clinic["upi_vpa"], clinic["name"], inv["total"], f"Bill {inv['number']}", inv["number"])), media_type="image/png")


@router.get("/invoices/{invoice_id}/bill.pdf")
def bill(invoice_id: str, format: str = "a4", c: Claims = Depends(optional_claims)):
    if c.role in ("anon", "reviewer"):
        raise forbidden("sign in to view bills")
    cc, inv = _claims_for_invoice(c, invoice_id)
    with tx(cc) as conn:
        clinic = load_clinic(conn, inv["clinic_id"])
        cfg = cfg_of(clinic)
        pat = conn.execute("SELECT name, phone FROM patients WHERE id=%s", (inv["patient_id"],)).fetchone()
        pays = conn.execute("SELECT kind, method, amount, status FROM payments WHERE invoice_id=%s ORDER BY created_at", (invoice_id,)).fetchall()
    pdf = billing.bill_pdf(clinic, cfg, inv, pat, pays, thermal=(format == "thermal"))
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{inv["number"]}.pdf"'})


@router.post("/invoices/{invoice_id}/payments")
def pay_at_desk(invoice_id: str, b: PayIn, c: Claims = Depends(desk)):
    with tx(c) as conn:
        inv = _load(conn, invoice_id)
        p = billing.record_payment(conn, inv, method=b.method, amount=b.amount, user_id=c.user_id, reference=b.reference)
        inv = billing.settle(conn, invoice_id)
        audit.log(conn, c, "payment.recorded", "payment", p["id"], {"method": b.method})
    return {"invoice_status": inv["status"], "receipt_no": inv["receipt_no"]}


@router.post("/invoices/{invoice_id}/void")
def void_invoice(invoice_id: str, c: Claims = Depends(desk)):
    with tx(c) as conn:
        inv = _load(conn, invoice_id)
        if inv["status"] != "unpaid" or billing.net_paid(conn, invoice_id) > 0:
            raise bad("only an unpaid invoice with no payments can be voided; refund a paid one instead", 409)
        conn.execute("UPDATE invoices SET status='void' WHERE id=%s", (invoice_id,))
        audit.log(conn, c, "invoice.voided", "invoice", invoice_id)
    return {"status": "void"}


@router.post("/invoices/{invoice_id}/refund")
def refund(invoice_id: str, b: RefundIn, c: Claims = Depends(owner_only)):
    with tx(c) as conn:
        inv = _load(conn, invoice_id)
        r = billing.refund(conn, inv, amount=b.amount, user_id=c.user_id, reason=b.reason)
        audit.log(conn, c, "payment.refunded", "payment", r["id"], {"amount": b.amount, "reason": b.reason})
    return {"refund_id": str(r["id"])}


@router.post("/invoices/{invoice_id}/pay-online")
def pay_online(invoice_id: str, c: Claims = Depends(patient_only)):
    """Patient starts an online payment. In test mode the 'gateway' is simulated, so no real money moves."""
    cc, inv = _claims_for_invoice(c, invoice_id)
    if inv["status"] != "unpaid":
        raise bad(f"this bill is {inv['status']}", 409)
    with tx(cc) as conn:
        clinic = load_clinic(conn, inv["clinic_id"])
        ref = "order_" + uuid.uuid4().hex[:20]
        p = conn.execute("INSERT INTO payments (clinic_id, invoice_id, method, amount, status, provider_ref) VALUES (%s,%s,'gateway',%s,'pending',%s) RETURNING id",
                         (inv["clinic_id"], invoice_id, inv["total"], ref)).fetchone()
    uri = billing.upi_uri(clinic["upi_vpa"], clinic["name"], inv["total"], f"Bill {inv['number']}", inv["number"]) if clinic.get("upi_vpa") else None
    return {"payment_id": str(p["id"]), "order_ref": ref, "amount": float(inv["total"]), "mode": settings().gateway_mode, "upi_uri": uri}


def _apply_gateway_event(body: bytes, sig: str) -> dict:
    if not check_signature(body, sig):
        raise bad("invalid signature", 401)
    try:
        ev = json.loads(body)
        clinic_id, ref, amount = ev["clinic_id"], ev["order_ref"], float(ev["amount"])
    except Exception:
        raise bad("malformed event")
    if ev.get("event") != "payment.captured":
        return {"ignored": ev.get("event")}
    with tx(system_for(clinic_id)) as conn:
        p = conn.execute("SELECT * FROM payments WHERE provider_ref=%s AND method='gateway' FOR UPDATE", (ref,)).fetchone()
        if not p:
            raise not_found("unknown order")
        if p["status"] == "succeeded":
            return {"duplicate": True}                       # a repeated confirmation is ignored
        if p["status"] != "pending":
            return {"ignored": p["status"]}
        if abs(float(p["amount"]) - amount) > 0.001:
            conn.execute("UPDATE payments SET status='failed', raw=%s WHERE id=%s", (json.dumps({"mismatch": amount}), p["id"]))
            audit.log(conn, system_for(clinic_id), "payment.amount_mismatch", "payment", p["id"], {"expected": float(p["amount"]), "got": amount})
            return {"failed": "amount mismatch"}
        conn.execute("UPDATE payments SET status='succeeded', raw=%s WHERE id=%s", (json.dumps({"gateway_payment_id": ev.get("gateway_payment_id")}), p["id"]))
        inv = billing.settle(conn, p["invoice_id"])          # marks paid + issues the receipt number, in the same transaction
        audit.log(conn, system_for(clinic_id), "payment.captured", "payment", p["id"])
    return {"ok": True, "invoice_status": inv["status"], "receipt_no": inv["receipt_no"]}


@router.post("/webhooks/gateway")
async def gateway_webhook(request: Request, x_signature: str = Header(default="")):
    return _apply_gateway_event(await request.body(), x_signature)


@router.post("/dev/gateway/simulate")
def simulate_gateway(b: SimIn, c: Claims = Depends(patient_only)):
    """Test mode only: plays the gateway's 'payment captured' webhook for the patient's own pending order."""
    if settings().gateway_mode != "test":
        raise forbidden("simulation is only available in test mode")
    with tx(c) as conn:
        p = conn.execute("SELECT * FROM payments WHERE provider_ref=%s", (b.order_ref,)).fetchone()   # RLS: only their own
    if not p:
        raise not_found("order not found")
    body = json.dumps({"event": "payment.captured", "clinic_id": str(p["clinic_id"]), "order_ref": b.order_ref,
                       "amount": float(p["amount"]), "gateway_payment_id": "pay_test_" + uuid.uuid4().hex[:10]}).encode()
    return _apply_gateway_event(body, sign(body))
