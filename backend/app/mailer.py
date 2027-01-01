"""Optional email through any SMTP provider. Does nothing (returns False) until SMTP_HOST and MAIL_FROM are set."""
import logging
import smtplib
from email.message import EmailMessage

from .config import settings

log = logging.getLogger("mailer")


def enabled() -> bool:
    s = settings()
    return bool(s.smtp_host and s.mail_from)


def send(to: str, subject: str, body: str) -> bool:
    s = settings()
    if not enabled():
        return False
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = s.mail_from, to, subject
    m.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as c:
            c.starttls()
            if s.smtp_user:
                c.login(s.smtp_user, s.smtp_pass)
            c.send_message(m)
        return True
    except Exception:   # never break the request because mail failed
        log.exception("mail failed")
        return False
