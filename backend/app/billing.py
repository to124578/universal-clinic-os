"""Invoices, payments, UPI QR and printable bills. Paid invoices are never edited; refunds are reversing entries.
No card data is ever stored: card payments are only *recorded* by staff after the machine confirms them."""
import io
import json
from datetime import datetime
from decimal import Decimal
from urllib.parse import quote

import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from .errors import bad
from .util import hhmm, now_utc

D = Decimal


def money(x) -> str:
    return f"{D(x):,.2f}"


def next_counter(conn, clinic_id, scope: str) -> int:
    return conn.execute("INSERT INTO counters (clinic_id, scope, value) VALUES (%s,%s,1) ON CONFLICT (clinic_id, scope) "
                        "DO UPDATE SET value = counters.value + 1 RETURNING value", (clinic_id, scope)).fetchone()["value"]


def create_invoice(conn, clinic: dict, *, patient_id, appointment_id, items: list[dict], user_id) -> dict:
    clean = []
    for it in items:
        qty, price = D(str(it.get("qty", 1))), D(str(it["price"]))
        if qty <= 0 or price < 0 or not str(it.get("name", "")).strip():
            raise bad("each item needs a name, a quantity above 0 and a price of 0 or more")
        clean.append({"name": str(it["name"]).strip()[:80], "qty": float(qty), "price": float(price), "amount": float(qty * price)})
    if not clean:
        raise bad("add at least one item")
    total = sum(D(str(c["amount"])) for c in clean)
    year = now_utc().year
    n = next_counter(conn, clinic["id"], f"invoice:{year}")
    return conn.execute(
        "INSERT INTO invoices (clinic_id, appointment_id, patient_id, number, items, total, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (clinic["id"], appointment_id, patient_id, f"INV-{year}-{n:05d}", json.dumps(clean), total, user_id)).fetchone()


def net_paid(conn, invoice_id) -> Decimal:
    r = conn.execute("SELECT coalesce(sum(CASE WHEN kind='payment' THEN amount ELSE -amount END),0) AS s FROM payments "
                     "WHERE invoice_id=%s AND status='succeeded'", (invoice_id,)).fetchone()
    return D(r["s"])


def settle(conn, invoice_id) -> dict:
    """One transaction: if the invoice is now fully paid, mark it paid and issue exactly one receipt number."""
    inv = conn.execute("SELECT * FROM invoices WHERE id=%s FOR UPDATE", (invoice_id,)).fetchone()
    if inv["status"] == "unpaid" and net_paid(conn, invoice_id) >= D(inv["total"]):
        rn = next_counter(conn, inv["clinic_id"], "receipt")
        inv = conn.execute("UPDATE invoices SET status='paid', paid_at=%s, receipt_no=%s WHERE id=%s RETURNING *",
                           (now_utc(), f"RCT-{rn:06d}", invoice_id)).fetchone()
    return inv


def record_payment(conn, invoice: dict, *, method: str, amount, user_id, reference: str | None = None) -> dict:
    """Staff records money received at the desk (cash, card machine, or a scanned UPI QR they have seen succeed)."""
    if method not in ("cash", "card", "upi_qr"):
        raise bad("method must be cash, card or upi_qr")
    if invoice["status"] != "unpaid":
        raise bad(f"invoice is {invoice['status']}", 409)
    amount = D(str(amount))
    due = D(invoice["total"]) - net_paid(conn, invoice["id"])
    if amount <= 0 or amount > due:
        raise bad(f"amount must be above 0 and at most the amount due ({money(due)})")
    p = conn.execute("INSERT INTO payments (clinic_id, invoice_id, method, amount, status, provider_ref, recorded_by) "
                     "VALUES (%s,%s,%s,%s,'succeeded',%s,%s) RETURNING *",
                     (invoice["clinic_id"], invoice["id"], method, amount, reference, user_id)).fetchone()
    return p


def refund(conn, invoice: dict, *, amount, user_id, reason: str) -> dict:
    paid = net_paid(conn, invoice["id"])
    amount = D(str(amount))
    if amount <= 0 or amount > paid:
        raise bad(f"refund must be above 0 and at most {money(paid)}")
    last = conn.execute("SELECT method FROM payments WHERE invoice_id=%s AND kind='payment' AND status='succeeded' ORDER BY created_at DESC LIMIT 1",
                        (invoice["id"],)).fetchone()
    if not last:
        raise bad("nothing to refund", 409)
    return conn.execute("INSERT INTO payments (clinic_id, invoice_id, kind, method, amount, status, raw, recorded_by) "
                        "VALUES (%s,%s,'refund',%s,%s,'succeeded',%s,%s) RETURNING *",
                        (invoice["clinic_id"], invoice["id"], last["method"], amount, json.dumps({"reason": reason}), user_id)).fetchone()


def upi_uri(vpa: str, payee: str, amount, note: str, ref: str) -> str:
    return f"upi://pay?pa={quote(vpa)}&pn={quote(payee[:40])}&am={D(amount):.2f}&cu=INR&tn={quote(note[:40])}&tr={quote(ref[:35])}"


def qr_png(data: str) -> bytes:
    img = qrcode.make(data, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def bill_pdf(clinic: dict, cfg: dict, inv: dict, patient: dict, payments: list[dict], thermal: bool = False) -> bytes:
    """Printable bill. thermal=True makes an 80 mm receipt for a till printer, otherwise A4."""
    buf = io.BytesIO()
    w, h = (80 * mm, 220 * mm) if thermal else A4
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setTitle(f"Bill {inv['number']}")
    m = 6 * mm if thermal else 20 * mm
    y = h - m
    big, mid, small = (11, 8, 7) if thermal else (18, 11, 9)

    def line(text, size=mid, bold=False, x=m, dy=None):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, str(text))
        y -= dy or size * 1.6

    line(clinic["name"], big, True)
    if clinic.get("address") or clinic.get("city"):
        line(", ".join(x for x in (clinic.get("address"), clinic.get("city")) if x), small)
    if clinic.get("phone"):
        line(f"Phone: {clinic['phone']}", small)
    y -= 4
    line(f"Bill {inv['number']}", mid, True)
    c.setFont("Helvetica", small)
    c.drawRightString(w - m, y + mid * 1.6, inv["created_at"].astimezone().strftime("%d %b %Y"))
    line(f"Patient: {patient['name']}" + (f"  ({patient['phone']})" if patient.get("phone") else ""), mid)
    y -= 4
    c.line(m, y + 6, w - m, y + 6)
    line("Item", small, True)
    y += small * 1.6
    c.setFont("Helvetica-Bold", small)
    c.drawRightString(w - m, y, "Amount")
    y -= small * 1.6
    for it in inv["items"]:
        qty = f"{it['qty']:g} x {money(it['price'])}" if it["qty"] != 1 else ""
        line(it["name"] + (f"  ({qty})" if qty else ""), mid)
        c.setFont("Helvetica", mid)
        c.drawRightString(w - m, y + mid * 1.6, money(it["amount"]))
    c.line(m, y + 6, w - m, y + 6)
    y -= 2
    line("Total (INR)", mid, True)
    c.setFont("Helvetica-Bold", mid)
    c.drawRightString(w - m, y + mid * 1.6, money(inv["total"]))
    y -= 4
    if inv["status"] == "paid":
        line(f"PAID  -  Receipt {inv['receipt_no']}", mid, True)
        for p in payments:
            if p["status"] == "succeeded":
                sign = "-" if p["kind"] == "refund" else ""
                line(f"{p['kind'].title()} {sign}{money(p['amount'])} by {p['method'].replace('_', ' ')}", small)
    else:
        line("UNPAID", mid, True)
        if clinic.get("upi_vpa") and not thermal:
            png = qr_png(upi_uri(clinic["upi_vpa"], clinic["name"], inv["total"], f"Bill {inv['number']}", inv["number"]))
            from reportlab.lib.utils import ImageReader
            c.drawImage(ImageReader(io.BytesIO(png)), m, y - 45 * mm, 40 * mm, 40 * mm)
            c.setFont("Helvetica", small)
            c.drawString(m + 44 * mm, y - 20 * mm, "Scan with any UPI app to pay")
            y -= 48 * mm
    y -= 6
    line("Computer-generated bill. Thank you.", small)
    c.showPage()
    c.save()
    return buf.getvalue()
