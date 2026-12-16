"""Camera registry.

* ``cameras``: every video source the platform watches (webcam, IP camera, video file),
  with its lens field of view and whether it is enabled.
* ``audit_events.action``: adds ``camera_created``, ``camera_updated`` and
  ``camera_deleted``.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIONS_BEFORE = (
    "signed_in",
    "signed_out",
    "password_changed",
    "session_revoked",
    "profile_updated",
    "user_created",
    "user_updated",
    "role_changed",
    "user_deactivated",
    "user_reactivated",
    "password_reset",
)
ACTIONS_AFTER = (*ACTIONS_BEFORE, "camera_created", "camera_updated", "camera_deleted")


def _in(column: str, values: Sequence[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{value}'" for value in values))


def upgrade() -> None:
    op.create_table(
        "cameras",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("source", sa.String(length=1024), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("mirror", sa.Boolean(), nullable=False),
        sa.Column("hfov_deg", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "hfov_deg >= 10 AND hfov_deg <= 170", name=op.f("ck_cameras_hfov_range")
        ),
        sa.CheckConstraint("length(key) >= 1", name=op.f("ck_cameras_key_not_empty")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cameras")),
        sa.UniqueConstraint("key", name=op.f("uq_cameras_key")),
    )
    with op.batch_alter_table("audit_events") as b:
        b.drop_constraint(op.f("ck_audit_events_action"), type_="check")
        b.create_check_constraint(op.f("ck_audit_events_action"), _in("action", ACTIONS_AFTER))


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM audit_events WHERE action IN "
            "('camera_created', 'camera_updated', 'camera_deleted')"
        )
    )
    with op.batch_alter_table("audit_events") as b:
        b.drop_constraint(op.f("ck_audit_events_action"), type_="check")
        b.create_check_constraint(op.f("ck_audit_events_action"), _in("action", ACTIONS_BEFORE))
    op.drop_table("cameras")
