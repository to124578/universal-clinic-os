from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from .db import ANON, Claims
from .errors import bad, forbidden
from .templates import merged

_bearer = HTTPBearer(auto_error=False)


def optional_claims(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Claims:
    if not creds:
        return ANON
    try:
        from .security import read_token
        p = read_token(creds.credentials)
    except jwt.PyJWTError:
        raise bad("session expired, please sign in again", 401)
    return Claims(user_id=p["sub"], clinic_id=p.get("cid"), role=p["role"])


def claims(c: Claims = Depends(optional_claims)) -> Claims:
    if c.role == "anon":
        raise bad("sign in required", 401)
    return c


def role_dep(*roles: str):
    def dep(c: Claims = Depends(claims)) -> Claims:
        if c.role not in roles:
            raise forbidden(f"this needs one of: {', '.join(roles)}")
        if c.role != "patient" and c.role != "reviewer" and not c.clinic_id:
            raise forbidden("no clinic on this account")
        return c
    return dep


staff = role_dep("owner", "receptionist", "doctor")
desk = role_dep("owner", "receptionist")
owner_only = role_dep("owner")
doctor_or_owner = role_dep("owner", "doctor")
patient_only = role_dep("patient")
reviewer_only = role_dep("reviewer")


def system_for(clinic_id) -> Claims:
    """The server acting for ONE clinic (after a verified webhook, a scheduler tick or the 2nd step of a booking)."""
    return Claims(user_id=None, clinic_id=str(clinic_id), role="system")


def load_clinic(conn, clinic_id) -> dict:
    from .errors import not_found
    c = conn.execute("SELECT * FROM clinics WHERE id=%s", (clinic_id,)).fetchone()
    if not c:
        raise not_found("clinic not found")
    return c


def cfg_of(clinic: dict) -> dict:
    return merged(clinic["template_key"], clinic["config"])
