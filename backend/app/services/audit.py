"""Recording audit events. Callers add events to their own transaction and commit it."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditAction, AuditEvent, User

#: Fields whose values are never written to the audit trail.
SECRET_FIELDS = frozenset({"password", "password_hash", "face_encoding"})


def record(
    db: Session,
    action: AuditAction,
    *,
    actor: User | None,
    target: User | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        action=action,
        actor_id=actor.id if actor is not None else None,
        actor_name=actor.name if actor is not None else None,
        target_id=target.id if target is not None else None,
        target_name=target.name if target is not None else None,
        details={k: v for k, v in (details or {}).items() if k not in SECRET_FIELDS} or None,
        ip_address=ip_address,
    )
    db.add(event)
    return event


def changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    """``{field: [old, new]}`` for every field whose value differs, secrets excluded."""
    return {
        field: [_plain(before.get(field)), _plain(value)]
        for field, value in after.items()
        if field not in SECRET_FIELDS and before.get(field) != value
    }


def _plain(value: Any) -> Any:
    # Enums are stored by value so the JSON stays readable.
    return getattr(value, "value", value)
