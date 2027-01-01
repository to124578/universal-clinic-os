"""Settings come from environment variables so the same code runs locally, on Render and in tests."""
import os
from functools import lru_cache


class Settings:
    def __init__(self) -> None:
        e = os.environ.get
        self.database_url = e("DATABASE_URL", "postgresql://postgres@127.0.0.1:5433/clinic")
        self.jwt_secret = e("JWT_SECRET", "dev-only-change-me-use-32-bytes-or-more")
        self.jwt_hours = int(e("JWT_HOURS", "12"))
        self.webhook_secret = e("WEBHOOK_SECRET", "dev-webhook-secret")
        self.cron_secret = e("CRON_SECRET", "dev-cron-secret")
        self.cors_origins = [o.strip() for o in e("CORS_ORIGINS", "*").split(",") if o.strip()]
        # "test" lets the demo simulate a gateway payment. Never use "test" with real money.
        self.gateway_mode = e("GATEWAY_MODE", "test")
        self.whatsapp_token = e("WHATSAPP_TOKEN", "")
        self.whatsapp_phone_id = e("WHATSAPP_PHONE_ID", "")
        self.pool_max = int(e("POOL_MAX", "10"))
        self.admin_database_url = e("ADMIN_DATABASE_URL", self.database_url)   # owner connection, used only by initdb/seed
        self.production = e("APP_ENV") == "production"
        self.trust_proxy = e("TRUST_PROXY", "0") == "1"
        self.rate_per_min = int(e("RATE_PER_MIN", "240"))
        self.auth_rate_per_min = int(e("AUTH_RATE_PER_MIN", "20"))
        self.lockout_attempts = int(e("LOCKOUT_ATTEMPTS", "5"))
        self.lockout_minutes = int(e("LOCKOUT_MINUTES", "15"))
        # optional email delivery (any SMTP provider with a free tier). Without it, password links are issued by a reviewer for staff accounts only.
        self.smtp_host = e("SMTP_HOST", "")
        self.smtp_port = int(e("SMTP_PORT", "587"))
        self.smtp_user = e("SMTP_USER", "")
        self.smtp_pass = e("SMTP_PASS", "")
        self.mail_from = e("MAIL_FROM", "")
        self.site_url = e("SITE_URL", "").rstrip("/")
        self.support_email = e("SUPPORT_EMAIL", "")
        self.support_phone = e("SUPPORT_PHONE", "")
        self.max_body_bytes = int(e("MAX_BODY_BYTES", str(1_000_000)))
        if self.jwt_secret == "dev-only-change-me-use-32-bytes-or-more" and e("APP_ENV") == "production":
            raise RuntimeError("Set JWT_SECRET in production")
        if self.production:
            weak = [n for n, v in (("JWT_SECRET", self.jwt_secret), ("WEBHOOK_SECRET", self.webhook_secret), ("CRON_SECRET", self.cron_secret)) if len(v) < 24 or v.startswith("dev-")]
            if weak:
                raise RuntimeError(f"Set strong (24+ characters) values for: {', '.join(weak)}")
            if "*" in self.cors_origins:
                raise RuntimeError("CORS_ORIGINS must list your website address in production, not *")
            if e("SEED_DEMO", "1") != "0" and e("ALLOW_DEMO_SEED") != "1":
                raise RuntimeError("SEED_DEMO must be 0 in production (demo accounts share a public password); set ALLOW_DEMO_SEED=1 only for a showcase")
            if self.gateway_mode == "test" and e("ALLOW_TEST_GATEWAY") != "1":
                raise RuntimeError("GATEWAY_MODE=test is for demos only; set ALLOW_TEST_GATEWAY=1 to confirm")


@lru_cache
def settings() -> Settings:
    return Settings()
