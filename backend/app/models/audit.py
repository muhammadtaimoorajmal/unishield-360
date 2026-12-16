"""Audit trail of security-relevant actions: sign-ins and changes to accounts and access."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime, enum_column


class AuditAction(StrEnum):
    SIGNED_IN = "signed_in"
    SIGNED_OUT = "signed_out"
    PASSWORD_CHANGED = "password_changed"
    SESSION_REVOKED = "session_revoked"
    PROFILE_UPDATED = "profile_updated"
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    ROLE_CHANGED = "role_changed"
    USER_DEACTIVATED = "user_deactivated"
    USER_REACTIVATED = "user_reactivated"
    PASSWORD_RESET = "password_reset"
    CAMERA_CREATED = "camera_created"
    CAMERA_UPDATED = "camera_updated"
    CAMERA_DELETED = "camera_deleted"
    POLICY_UPDATED = "policy_updated"


class AuditEvent(Base):
    """One recorded action. Rows are append-only; nothing in the app updates them.

    ``actor`` is who did it (``None`` for the command line), ``target`` the account it
    affected. Both are kept as plain ids with ``SET NULL`` so that deleting a user never
    deletes history; ``actor_name`` and ``target_name`` preserve who they were.
    """

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    action: Mapped[AuditAction] = mapped_column(enum_column(AuditAction, "action"), index=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    actor_name: Mapped[str | None] = mapped_column(String(120))
    target_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    target_name: Mapped[str | None] = mapped_column(String(120))
    #: What changed, e.g. ``{"role": ["faculty", "admin"]}``. Never contains secrets.
    details: Mapped[dict | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
