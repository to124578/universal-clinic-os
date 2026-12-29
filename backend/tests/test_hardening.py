"""Brute-force protection, rate limits, headers, password rules, tampered tokens."""
import jwt
import pytest

from app import protect
from app.config import settings


def test_login_lockout_after_repeated_failures(api, new_patient):
    tok, email = new_patient("Lock Me")[0], None
    me = api.get("/auth/me", tok).json()["user"]["email"]
    for _ in range(settings().lockout_attempts):
        api.post("/auth/login", json={"email": me, "password": "wrong-pass-1"}, expect=401)
    r = api.post("/auth/login", json={"email": me, "password": "wrong-pass-1"}, expect=None)
    assert r.status_code == 429
    # even the correct password is refused while locked
    api.post("/auth/login", json={"email": me, "password": "Clinic-test-91"}, expect=429)


def test_successful_login_clears_failures(api, new_patient):
    me = api.get("/auth/me", new_patient("Clear")[0]).json()["user"]["email"]
    for _ in range(settings().lockout_attempts - 1):
        api.post("/auth/login", json={"email": me, "password": "nope-nope-1"}, expect=401)
    api.post("/auth/login", json={"email": me, "password": "Clinic-test-91"}, expect=200)
    api.post("/auth/login", json={"email": me, "password": "nope-nope-1"}, expect=401)


def test_auth_rate_limit_per_ip(api, monkeypatch):
    monkeypatch.setenv("AUTH_RATE_PER_MIN", "5")
    settings.cache_clear()
    try:
        codes = [api.post("/auth/login", json={"email": f"x{i}@a.dev", "password": "whatever-1"}, expect=None).status_code for i in range(8)]
        assert codes[:5] == [401] * 5 and set(codes[5:]) == {429}
    finally:
        monkeypatch.undo(); settings.cache_clear(); protect.reset()


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_oversized_body_rejected(client):
    r = client.post("/api/auth/login", content=b"x" * 10, headers={"content-length": "5000000", "content-type": "application/json"})
    assert r.status_code == 413


@pytest.mark.parametrize("pw", ["short1", "password123", "onlyletters", "12345678", "aaaaaaaa1"])
def test_weak_passwords_rejected(api, pw):
    r = api.post("/auth/register", json={"email": "weak@a.dev", "password": pw, "full_name": "Weak One"}, expect=None)
    assert r.status_code in (400, 422)


def test_forged_and_expired_tokens_rejected(api, new_patient):
    good = new_patient("Real")[0]
    uid = jwt.decode(good, options={"verify_signature": False})["sub"]
    forged = jwt.encode({"sub": uid, "cid": None, "role": "owner", "exp": 9999999999}, "wrong-secret-wrong-secret-wrong", algorithm="HS256")
    none_alg = jwt.encode({"sub": uid, "role": "owner"}, None, algorithm="none")
    expired = jwt.encode({"sub": uid, "role": "patient", "exp": 1}, settings().jwt_secret, algorithm="HS256")
    for t in (forged, none_alg, expired, "garbage"):
        api.get("/auth/me", t, expect=401)


def test_role_in_token_cannot_be_escalated(api, new_patient, make_clinic):
    """A patient's real token is valid, but staff-only endpoints must still refuse it."""
    cl = make_clinic()
    pt = new_patient("Pat")[0]
    for path in ("/queue", "/reception/patients?q=a", "/clinic/audit"):
        assert api.get(path, pt, expect=None).status_code in (401, 403, 404, 422)


def test_production_refuses_weak_config(monkeypatch):
    from app.config import Settings
    monkeypatch.setenv("APP_ENV", "production")
    for bad in ({"JWT_SECRET": "dev-only-change-me-use-32-bytes-or-more"},
                {"JWT_SECRET": "x" * 40, "WEBHOOK_SECRET": "short", "CRON_SECRET": "y" * 40},
                {"JWT_SECRET": "x" * 40, "WEBHOOK_SECRET": "w" * 40, "CRON_SECRET": "y" * 40, "CORS_ORIGINS": "*"}):
        for k, v in bad.items():
            monkeypatch.setenv(k, v)
        with pytest.raises(RuntimeError):
            Settings()


def test_lockout_is_shared_between_api_copies(api, new_patient):
    """The lock lives in the database, so a second API process (load balancer) sees it too."""
    from app import protect
    me = api.get("/auth/me", new_patient("Shared Lock")[0]).json()["user"]["email"]
    for _ in range(settings().lockout_attempts):
        api.post("/auth/login", json={"email": me, "password": "wrong-pass-1"}, expect=401)
    with protect._lock:
        protect._hits.clear()                      # simulate a brand-new process: memory is empty
    assert protect.login_locked(me) > 0
    assert protect.login_locked(me.upper()) > 0    # case does not matter
    api.post("/auth/login", json={"email": me, "password": "Clinic-test-91"}, expect=429)


def test_production_refuses_demo_accounts_and_test_payments(monkeypatch):
    from app.config import Settings
    good = {"APP_ENV": "production", "JWT_SECRET": "j" * 40, "WEBHOOK_SECRET": "w" * 40, "CRON_SECRET": "c" * 40,
            "CORS_ORIGINS": "https://clinic.example", "GATEWAY_MODE": "live", "SEED_DEMO": "0"}
    for k, v in good.items():
        monkeypatch.setenv(k, v)
    Settings()                                      # a clean production config is accepted
    monkeypatch.setenv("SEED_DEMO", "1")
    with pytest.raises(RuntimeError):
        Settings()                                  # demo accounts in production need explicit confirmation
    monkeypatch.setenv("ALLOW_DEMO_SEED", "1")
    Settings()
    monkeypatch.setenv("GATEWAY_MODE", "test")
    with pytest.raises(RuntimeError):
        Settings()                                  # test payments too
