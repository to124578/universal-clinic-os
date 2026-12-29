"""Request protection: rate limiting, login lockout, security headers, body-size cap.
Sign-in lockout is stored in the database, so it is shared by every API copy behind a load balancer.
The per-IP request limiter is per process: run it behind the host's firewall / load balancer (Amplify WAF, Render) for a shared limit."""
import threading
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

from .config import settings
from .db import tx

_lock = threading.Lock()
_hits: dict[str, deque] = defaultdict(deque)


def reset() -> None:
    with _lock:
        _hits.clear()
    try:
        with tx(db_role="app_auth") as c:
            c.execute("DELETE FROM login_throttle")
    except Exception:   # database not ready yet (very first test setup)
        pass


def _allow(key: str, limit: int, window: int = 60) -> bool:
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def client_ip(request: Request) -> str:
    # Render/Vercel/nginx put the real client first in X-Forwarded-For; only trust it when TRUST_PROXY=1
    if settings().trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def login_locked(email: str) -> int:
    """Seconds left on a lock, or 0."""
    with tx(db_role="app_auth") as c:
        r = c.execute("SELECT greatest(0, ceil(extract(epoch FROM locked_until - now())))::int AS s FROM login_throttle WHERE email=%s AND locked_until > now()",
                      (email.strip().lower(),)).fetchone()
    return r["s"] if r else 0


def login_failed(email: str) -> None:
    s, k = settings(), email.strip().lower()
    with tx(db_role="app_auth") as c:
        c.execute("DELETE FROM login_throttle WHERE window_start < now() - interval '1 day' AND (locked_until IS NULL OR locked_until < now())")
        c.execute("INSERT INTO login_throttle (email) VALUES (%s) ON CONFLICT DO NOTHING", (k,))
        row = c.execute("SELECT * FROM login_throttle WHERE email=%s FOR UPDATE", (k,)).fetchone()
        stale = row["window_start"] is None or c.execute("SELECT %s < now() - make_interval(mins => %s) AS old", (row["window_start"], s.lockout_minutes)).fetchone()["old"]
        fails = 1 if stale else row["fails"] + 1
        if fails >= s.lockout_attempts:
            c.execute("UPDATE login_throttle SET fails=0, window_start=now(), locked_until=now() + make_interval(mins => %s) WHERE email=%s", (s.lockout_minutes, k))
        else:
            c.execute("UPDATE login_throttle SET fails=%s, window_start=CASE WHEN %s THEN now() ELSE window_start END WHERE email=%s", (fails, stale, k))


def login_ok(email: str) -> None:
    with tx(db_role="app_auth") as c:
        c.execute("DELETE FROM login_throttle WHERE email=%s", (email.strip().lower(),))


HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-site",
    "Cache-Control": "no-store",
}


async def guard(request: Request, call_next):
    s = settings()
    path = request.url.path
    ip = client_ip(request)
    # body size cap
    try:
        if int(request.headers.get("content-length") or 0) > s.max_body_bytes:
            return JSONResponse({"detail": "request too large"}, status_code=413, headers=HEADERS)
    except ValueError:
        return JSONResponse({"detail": "bad request"}, status_code=400, headers=HEADERS)
    if path.startswith("/api/") and path != "/api/health":
        if not _allow("g:" + ip, s.rate_per_min):
            return JSONResponse({"detail": "too many requests, please wait a minute and try again"}, status_code=429,
                                headers={**HEADERS, "Retry-After": "60"})
        if path.startswith("/api/auth/") and request.method == "POST" and not _allow("a:" + ip, s.auth_rate_per_min):
            return JSONResponse({"detail": "too many sign-in attempts, please wait a minute"}, status_code=429,
                                headers={**HEADERS, "Retry-After": "60"})
    resp = await call_next(request)
    for k, v in HEADERS.items():
        if k == "Cache-Control" and "cache-control" in resp.headers:
            continue
        resp.headers.setdefault(k, v)
    if s.production:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    if "server" in resp.headers:
        del resp.headers["server"]
    return resp
