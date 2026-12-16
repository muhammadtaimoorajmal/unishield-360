"""Evidence pipeline: clips, merged repeats and retention.

* ``violations``: ``clip_path`` (a short video of the seconds around the event),
  ``occurrences`` and ``last_seen_at`` (repeats of the same people merged into one
  event) and ``evidence_deleted_at`` (when the retention policy deleted its files).
* ``site_policies``: ``clips_enabled``, ``merge_minutes``, ``retention_days`` and
  ``dismissed_retention_days``. Existing installations keep the defaults (clips on,
  repeats merged within 5 minutes, evidence kept 90 days, dismissed evidence 7 days).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY_COLUMNS = ("clips_enabled", "merge_minutes", "retention_days", "dismissed_retention_days")


def upgrade() -> None:
    with op.batch_alter_table("violations") as b:
        b.add_column(sa.Column("clip_path", sa.String(length=255), nullable=True))
        b.add_column(sa.Column("occurrences", sa.Integer(), nullable=False, server_default="1"))
        b.add_column(sa.Column("last_seen_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("evidence_deleted_at", sa.DateTime(), nullable=True))
    with op.batch_alter_table("violations") as b:
        # The default only filled existing rows; the application sets the value.
        b.alter_column("occurrences", server_default=None)
        b.create_check_constraint(op.f("ck_violations_occurrences_positive"), "occurrences >= 1")

    with op.batch_alter_table("site_policies") as b:
        b.add_column(
            sa.Column("clips_enabled", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        b.add_column(sa.Column("merge_minutes", sa.Integer(), nullable=False, server_default="5"))
        b.add_column(sa.Column("retention_days", sa.Integer(), nullable=False, server_default="90"))
        b.add_column(
            sa.Column("dismissed_retention_days", sa.Integer(), nullable=False, server_default="7")
        )
    with op.batch_alter_table("site_policies") as b:
        for column in POLICY_COLUMNS:
            b.alter_column(column, server_default=None)
        b.create_check_constraint(
            op.f("ck_site_policies_merge_range"), "merge_minutes >= 0 AND merge_minutes <= 60"
        )
        b.create_check_constraint(
            op.f("ck_site_policies_retention_range"),
            "retention_days >= 1 AND retention_days <= 3650",
        )
        b.create_check_constraint(
            op.f("ck_site_policies_dismissed_retention_range"),
            "dismissed_retention_days >= 0 AND dismissed_retention_days <= 3650",
        )


def downgrade() -> None:
    with op.batch_alter_table("site_policies") as b:
        b.drop_constraint(op.f("ck_site_policies_dismissed_retention_range"), type_="check")
        b.drop_constraint(op.f("ck_site_policies_retention_range"), type_="check")
        b.drop_constraint(op.f("ck_site_policies_merge_range"), type_="check")
        for column in reversed(POLICY_COLUMNS):
            b.drop_column(column)
    with op.batch_alter_table("violations") as b:
        b.drop_constraint(op.f("ck_violations_occurrences_positive"), type_="check")
        for column in ("evidence_deleted_at", "last_seen_at", "occurrences", "clip_path"):
            b.drop_column(column)
