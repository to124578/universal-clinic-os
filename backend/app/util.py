import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc


_clock = None  # tests set a callable here to freeze or advance time


def now_utc() -> datetime:
    return _clock() if _clock else datetime.now(UTC)


def tz_of(cfg: dict) -> ZoneInfo:
    try:
        return ZoneInfo(cfg.get("timezone", "Asia/Kolkata"))
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def local_today(cfg: dict, now: datetime | None = None) -> date:
    return (now or now_utc()).astimezone(tz_of(cfg)).date()


def at(day: date, t: time, cfg: dict) -> datetime:
    """A clinic-local wall-clock time on `day`, as an aware datetime."""
    return datetime.combine(day, t, tzinfo=tz_of(cfg))


def fmt_token(prefix: str, seq: int, width: int) -> str:
    return f"{prefix}-{str(seq).zfill(width)}"


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "clinic"


def mask(s: str | None, keep: int = 3) -> str | None:
    if not s:
        return None
    return "*" * max(len(s) - keep, 0) + s[-keep:]


def hhmm(d: datetime, cfg: dict) -> str:
    return d.astimezone(tz_of(cfg)).strftime("%I:%M %p").lstrip("0")


def minutes(n: float) -> timedelta:
    return timedelta(minutes=n)
