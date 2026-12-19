"""Audit log helper. Every view / rank / decision / export / erase is recorded."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditLog, User
from ..security.pii import redact


def log_event(
    db: Session,
    user: User | None,
    action: str,
    resource_type: str,
    resource_id: object | None = None,
    details: str = "",
    commit: bool = True,
) -> AuditLog:
    entry = AuditLog(
        user_id=user.id if user else None,
        user_email=user.email if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details=redact(details)[:2000],
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
