"""Shared pagination and audit logging helpers."""

from __future__ import annotations

import json
import math
from typing import Any

from sqlalchemy.orm import Query, Session

from database.models import AuditLog


def paginate_query(query: Query[Any], page: int, page_size: int) -> tuple[list[Any], int, int]:
    """Return (items, total_count, total_pages) for an ORM query."""
    total = query.count()
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return items, total, total_pages


def record_audit_log(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Persist an audit log entry inside the active transaction."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details_json=json.dumps(details, default=str) if details else None,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry
