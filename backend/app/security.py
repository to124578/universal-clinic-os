"""Passwords (scrypt from the standard library) and JWTs."""
import base64
import hashlib
import hmac
import os
import time

import jwt

from .config import settings


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "s1$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False


def make_token(user_id: str, clinic_id, role: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": user_id, "cid": clinic_id, "role": role, "iat": now,
                       "exp": now + settings().jwt_hours * 3600}, settings().jwt_secret, algorithm="HS256")


def read_token(token: str) -> dict:
    return jwt.decode(token, settings().jwt_secret, algorithms=["HS256"])


def sign(body: bytes) -> str:
    return hmac.new(settings().webhook_secret.encode(), body, hashlib.sha256).hexdigest()


def check_signature(body: bytes, sig: str) -> bool:
    return hmac.compare_digest(sign(body), sig or "")
