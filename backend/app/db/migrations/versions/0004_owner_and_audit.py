"""Platform owner role and the audit trail.

* ``users``: the ``role`` CHECK constraint gains ``owner``.
* ``audit_events``: append-only record of sign-ins and account and access changes.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES_BEFORE = ("student", "faculty", "security", "admin")
ROLES_AFTER = ("student", "faculty", "security", "admin", "owner")
ACTIONS = (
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


def _in(column: str, values: Sequence[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{value}'" for value in values))


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_constraint(op.f("ck_users_role"), type_="check")
        b.create_check_constraint(op.f("ck_users_role"), _in("role", ROLES_AFTER))

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("actor_name", sa.String(length=120), nullable=True),
        sa.Column("target_id", sa.Integer(), nullable=True),
        sa.Column("target_name", sa.String(length=120), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.CheckConstraint(_in("action", ACTIONS), name=op.f("ck_audit_events_action")),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_events_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["users.id"],
            name=op.f("fk_audit_events_target_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(op.f("ix_audit_events_action"), "audit_events", ["action"])
    op.create_index(op.f("ix_audit_events_actor_id"), "audit_events", ["actor_id"])
    op.create_index(op.f("ix_audit_events_created_at"), "audit_events", ["created_at"])
    op.create_index(op.f("ix_audit_events_target_id"), "audit_events", ["target_id"])


def downgrade() -> None:
    op.drop_table("audit_events")
    # Owners cannot exist under the old role set; they become administrators.
    op.execute("UPDATE users SET role = 'admin' WHERE role = 'owner'")
    with op.batch_alter_table("users") as b:
        b.drop_constraint(op.f("ck_users_role"), type_="check")
        b.create_check_constraint(op.f("ck_users_role"), _in("role", ROLES_BEFORE))
