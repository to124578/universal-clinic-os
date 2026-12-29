import re

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import protect
from ..db import Claims, tx
from ..deps import Depends, claims
from ..errors import bad
from ..security import hash_password, make_token, verify_password
from ..templates import TEMPLATES
from ..util import mask, slugify

router = APIRouter(prefix="/auth", tags=["auth"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Register(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=80)
    phone: str | None = Field(default=None, max_length=20)


class Login(BaseModel):
    email: str
    password: str


class ClinicIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    template_key: str
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    upi_vpa: str | None = None
    reg_ref: str | None = Field(default=None, description="clinic registration number; only a masked form is stored")


class RegisterClinic(BaseModel):
    owner: Register
    clinic: ClinicIn


COMMON = {"password", "password1", "12345678", "123456789", "1234567890", "qwerty123", "iloveyou", "admin123", "welcome1", "letmein123", "password123"}


def _check_password(pw: str) -> None:
    if len(pw) < 8 or pw.lower() in COMMON or not any(ch.isalpha() for ch in pw) or not any(ch.isdigit() for ch in pw) or len(set(pw)) < 4:
        raise bad("choose a password of at least 8 characters with letters and numbers, that is not a common one")


def _check(r: Register) -> None:
    _check_password(r.password)
    if not EMAIL.match(r.email):
        raise bad("enter a valid email address")
    if r.phone and not re.match(r"^\+?[0-9 ]{8,15}$", r.phone):
        raise bad("enter a valid phone number")


def _insert_user(conn, r: Register, role: str, clinic_id=None) -> dict:
    if conn.execute("SELECT 1 FROM users WHERE lower(email)=lower(%s)", (r.email,)).fetchone():
        raise bad("this email is already registered", 409)
    return conn.execute("INSERT INTO users (clinic_id, role, email, phone, password_hash, full_name) VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
                        (clinic_id, role, r.email.strip(), r.phone, hash_password(r.password), r.full_name.strip())).fetchone()


def _session(u: dict) -> dict:
    cid = str(u["clinic_id"]) if u["clinic_id"] else None
    return {"token": make_token(str(u["id"]), cid, u["role"]),
            "user": {"id": str(u["id"]), "name": u["full_name"], "role": u["role"], "clinic_id": cid, "email": u["email"]}}


@router.post("/register")
def register(r: Register):
    """Patient sign-up. One account works with every clinic."""
    _check(r)
    with tx(db_role="app_auth") as conn:
        return _session(_insert_user(conn, r, "patient"))


@router.post("/login")
def login(r: Login):
    wait = protect.login_locked(r.email)
    if wait:
        raise bad(f"too many wrong attempts. Try again in {(wait + 59) // 60} minutes", 429)
    with tx(db_role="app_auth") as conn:
        u = conn.execute("SELECT * FROM users WHERE lower(email)=lower(%s)", (r.email.strip(),)).fetchone()
    # same message for unknown email and wrong password
    if not u or not u["active"] or not verify_password(r.password, u["password_hash"]):
        protect.login_failed(r.email)
        raise bad("wrong email or password", 401)
    protect.login_ok(r.email)
    return _session(u)


@router.post("/register-clinic")
def register_clinic(r: RegisterClinic):
    """Step 1 of onboarding: creates the owner account and a DRAFT clinic. It stays in a sandbox until a reviewer verifies it."""
    _check(r.owner)
    if r.clinic.template_key not in TEMPLATES:
        raise bad(f"template must be one of: {', '.join(TEMPLATES)}")
    with tx(db_role="app_auth") as conn:
        base = slugify(r.clinic.name)
        slug, n = base, 1
        while conn.execute("SELECT 1 FROM clinics WHERE slug=%s", (slug,)).fetchone():
            n += 1
            slug = f"{base}-{n}"
        c = conn.execute(
            "INSERT INTO clinics (name, slug, template_key, city, address, phone, upi_vpa, reg_ref_masked) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (r.clinic.name.strip(), slug, r.clinic.template_key, r.clinic.city, r.clinic.address, r.clinic.phone, r.clinic.upi_vpa, mask(r.clinic.reg_ref))).fetchone()
        u = _insert_user(conn, r.owner, "owner", c["id"])
        conn.execute("UPDATE clinics SET owner_id=%s WHERE id=%s", (u["id"], c["id"]))
        return _session(u)


@router.get("/me")
def me(c: Claims = Depends(claims)):
    with tx(c) as conn:
        u = conn.execute("SELECT id, full_name, email, phone, role, clinic_id FROM users WHERE id=%s", (c.user_id,)).fetchone()
        clinic = conn.execute("SELECT id, name, status, template_key FROM clinics WHERE id=%s", (c.clinic_id,)).fetchone() if c.clinic_id else None
    if not u:
        raise bad("account not found", 401)
    return {"user": {**u, "id": str(u["id"]), "clinic_id": str(u["clinic_id"]) if u["clinic_id"] else None},
            "clinic": {**clinic, "id": str(clinic["id"])} if clinic else None}
