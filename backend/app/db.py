"""Database access. Every request runs in ONE transaction as a restricted role with claims set
locally (SET LOCAL / set_config(..., true)), so PostgreSQL row-level security decides what is visible."""
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, Optional

from psycopg import Connection
from psycopg.errors import UniqueViolation  # noqa: F401  (re-exported for callers)
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

_pool: Optional[ConnectionPool] = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        s = settings()
        _pool = ConnectionPool(s.database_url, min_size=1, max_size=s.pool_max, open=False,
                               kwargs={"row_factory": dict_row, "autocommit": False}, timeout=15)
        _pool.open(wait=True, timeout=20)
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@dataclass(frozen=True)
class Claims:
    user_id: Optional[str] = None
    clinic_id: Optional[str] = None
    role: str = "anon"


ANON = Claims()


@contextmanager
def tx(claims: Claims = ANON, db_role: str = "app_user") -> Iterator[Connection]:
    """Open a transaction as `db_role` with the caller's claims. Commits on success, rolls back on error."""
    if db_role not in ("app_user", "app_auth", "app_jobs"):
        raise ValueError("bad role")
    with pool().connection() as conn:
        with conn.transaction():
            conn.execute(f"SET LOCAL ROLE {db_role}")
            conn.execute(
                "SELECT set_config('app.user_id', %s, true), set_config('app.clinic_id', %s, true), set_config('app.role', %s, true)",
                (claims.user_id or "", claims.clinic_id or "", claims.role))
            yield conn
