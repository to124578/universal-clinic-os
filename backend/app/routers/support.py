"""Contact messages and password reset. Reset links are single use, expire in 30 minutes and only a hash of the token is stored."""
import hashlib
import secrets

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .. import audit, mailer, protect
from ..config import settings
from ..db import Claims, tx
from ..deps import reviewer_only
from ..errors import bad, not_found
from ..security import hash_password
from .auth import EMAIL, _check_password

router = APIRouter(tags=["support"])
GENERIC = {"ok": True, "message": "If that email is registered, we have started the reset. Check your inbox, or ask the clinic owner to contact support."}


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def _link(token: str) -> str:
    s = settings()
    base = s.site_url or (s.cors_origins[0] if s.cors_origins and s.cors_origins[0] != "*" else "")
    return f"{base}/reset?token={token}"


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(max_length=120)
    topic: str = Field(default="general", max_length=30)
    message: str = Field(min_length=10, max_length=2000)


class ForgotIn(BaseModel):
    email: str = Field(max_length=120)


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)


@router.get("/public/support")
def support_info():
    s = settings()
    return {"email": s.support_email or None, "phone": s.support_phone or None, "email_reset": mailer.enabled(), "gateway_mode": s.gateway_mode}


@router.post("/public/contact")
def contact(b: ContactIn, request: Request):
    if not EMAIL.match(b.email):
        raise bad("enter a valid email address")
    if not protect._allow("contact:" + protect.client_ip(request), 5, 3600):
        raise bad("too many messages from this network, please try again later", 429)
    with tx(db_role="app_auth") as conn:
        conn.execute("INSERT INTO contact_messages (name, email, topic, message) VALUES (%s,%s,%s,%s)", (b.name.strip(), b.email.strip(), b.topic.strip() or "general", b.message.strip()))
    return {"ok": True}


@router.post("/auth/forgot")
def forgot(b: ForgotIn):
    with tx(db_role="app_auth") as conn:
        u = conn.execute("SELECT id, email, role, active FROM users WHERE lower(email)=lower(%s)", (b.email.strip(),)).fetchone()
        if not u or not u["active"]:
            return GENERIC
        conn.execute("DELETE FROM password_resets WHERE user_id=%s AND status IN ('requested','issued')", (u["id"],))
        if mailer.enabled():
            token = secrets.token_urlsafe(32)
            conn.execute("INSERT INTO password_resets (user_id, email, user_role, token_hash, status, expires_at) VALUES (%s,%s,%s,%s,'issued', now() + interval '30 minutes')",
                         (u["id"], u["email"], u["role"], _hash(token)))
            mailer.send(u["email"], "Reset your Universal Clinic OS password", f"Open this link within 30 minutes to choose a new password:\n\n{_link(token)}\n\nIf you did not ask for this, ignore this message.")
        elif u["role"] != "patient":
            conn.execute("INSERT INTO password_resets (user_id, email, user_role) VALUES (%s,%s,%s)", (u["id"], u["email"], u["role"]))
    return GENERIC


@router.post("/auth/reset")
def reset(b: ResetIn):
    _check_password(b.password)
    with tx(db_role="app_auth") as conn:
        r = conn.execute("SELECT id, user_id FROM password_resets WHERE token_hash=%s AND status='issued' AND expires_at > now() FOR UPDATE", (_hash(b.token),)).fetchone()
        if not r:
            raise bad("this link is invalid or has expired. Ask for a new one.", 400)
        conn.execute("UPDATE users SET password_hash=%s WHERE id=%s", (hash_password(b.password), r["user_id"]))
        conn.execute("UPDATE password_resets SET status='used', token_hash=NULL WHERE id=%s", (r["id"],))
    return {"ok": True}


# ---- reviewer tools ----
@router.get("/admin/password-resets")
def list_resets(c: Claims = Depends(reviewer_only)):
    with tx(c) as conn:
        rows = conn.execute("SELECT id, email, user_role, status, created_at, expires_at FROM password_resets WHERE status IN ('requested','issued') ORDER BY created_at DESC LIMIT 100").fetchall()
    return [{**r, "id": str(r["id"])} for r in rows]


@router.post("/admin/password-resets/{rid}/issue")
def issue_reset(rid: str, c: Claims = Depends(reviewer_only)):
    token = secrets.token_urlsafe(32)
    with tx(c) as conn:
        r = conn.execute("SELECT id FROM password_resets WHERE id=%s AND status IN ('requested','issued')", (rid,)).fetchone()
        if not r:
            raise not_found("request not found")
        conn.execute("UPDATE password_resets SET token_hash=%s, status='issued', expires_at=now() + interval '30 minutes' WHERE id=%s", (_hash(token), rid))
        audit.log(conn, c, "password_reset.issued", "password_reset", rid)
    return {"link": _link(token), "expires_in_minutes": 30}


@router.get("/admin/messages")
def list_messages(c: Claims = Depends(reviewer_only)):
    with tx(c) as conn:
        rows = conn.execute("SELECT id, name, email, topic, message, handled, created_at FROM contact_messages ORDER BY handled, created_at DESC LIMIT 200").fetchall()
    return [{**r, "id": str(r["id"])} for r in rows]


@router.post("/admin/messages/{mid}/handled")
def handled(mid: str, c: Claims = Depends(reviewer_only)):
    with tx(c) as conn:
        n = conn.execute("UPDATE contact_messages SET handled=true WHERE id=%s", (mid,)).rowcount
    if not n:
        raise not_found("message not found")
    return {"ok": True}
