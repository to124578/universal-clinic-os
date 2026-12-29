import json
from .db import Claims


def log(conn, c: Claims, action: str, entity: str | None = None, entity_id=None, meta: dict | None = None, clinic_id=None) -> None:
    conn.execute(
        "INSERT INTO audit_log (clinic_id, actor_id, actor_role, action, entity, entity_id, meta) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (clinic_id or c.clinic_id, c.user_id, c.role, action, entity, str(entity_id) if entity_id else None, json.dumps(meta or {})))
