"""Site detection policy, edited in the web app.

* ``site_policies``: one row with the rules every camera applies (the men's uniform in
  words, how strictly it is judged, and the site-wide rule switches). The application
  fills it from its settings on first start.
* ``audit_events.action``: adds ``policy_updated``.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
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
    "camera_created",
    "camera_updated",
    "camera_deleted",
)
ACTIONS_AFTER = (*ACTIONS_BEFORE, "policy_updated")


def _in(column: str, values: Sequence[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{value}'" for value in values))


def upgrade() -> None:
    op.create_table(
        "site_policies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("uniform_enabled", sa.Boolean(), nullable=False),
        sa.Column("uniform_top", sa.String(length=80), nullable=False),
        sa.Column("uniform_bottoms", sa.JSON(), nullable=False),
        sa.Column("uniform_threshold", sa.Float(), nullable=False),
        sa.Column("mixing_enabled", sa.Boolean(), nullable=False),
        sa.Column("mixing_min_seconds", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_name", sa.String(length=120), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_site_policies_single_row")),
        sa.CheckConstraint(
            "uniform_threshold >= -0.2 AND uniform_threshold <= 0.2",
            name=op.f("ck_site_policies_threshold_range"),
        ),
        sa.CheckConstraint(
            "mixing_min_seconds >= 0 AND mixing_min_seconds <= 60",
            name=op.f("ck_site_policies_min_seconds_range"),
        ),
        sa.CheckConstraint("length(uniform_top) >= 2", name=op.f("ck_site_policies_top_not_empty")),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_site_policies_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_policies")),
    )
    with op.batch_alter_table("audit_events") as b:
        b.drop_constraint(op.f("ck_audit_events_action"), type_="check")
        b.create_check_constraint(op.f("ck_audit_events_action"), _in("action", ACTIONS_AFTER))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM audit_events WHERE action = 'policy_updated'"))
    with op.batch_alter_table("audit_events") as b:
        b.drop_constraint(op.f("ck_audit_events_action"), type_="check")
        b.create_check_constraint(op.f("ck_audit_events_action"), _in("action", ACTIONS_BEFORE))
    op.drop_table("site_policies")
