"""Site calibration: per-camera rules, zones and structured event facts.

* ``cameras``: ``mixing_enabled``, ``uniform_enabled``, ``mixing_distance_m``,
  ``distance_scale`` and ``zones`` (watch and ignore areas drawn on the picture).
* ``violations.facts``: what happened, as data the web app can put into words in any
  language, with a close-up of each person involved.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("cameras") as b:
        b.add_column(
            sa.Column("mixing_enabled", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        b.add_column(
            sa.Column("uniform_enabled", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        b.add_column(
            sa.Column("mixing_distance_m", sa.Float(), nullable=False, server_default="5.0")
        )
        b.add_column(sa.Column("distance_scale", sa.Float(), nullable=False, server_default="1.0"))
        b.add_column(sa.Column("zones", sa.JSON(), nullable=False, server_default="[]"))
    # The defaults were only needed to fill existing rows; the application sets them.
    with op.batch_alter_table("cameras") as b:
        for column in (
            "mixing_enabled",
            "uniform_enabled",
            "mixing_distance_m",
            "distance_scale",
            "zones",
        ):
            b.alter_column(column, server_default=None)
        b.create_check_constraint(
            op.f("ck_cameras_mixing_distance_range"),
            "mixing_distance_m >= 0.5 AND mixing_distance_m <= 50",
        )
        b.create_check_constraint(
            op.f("ck_cameras_scale_range"), "distance_scale >= 0.25 AND distance_scale <= 4"
        )
    with op.batch_alter_table("violations") as b:
        b.add_column(sa.Column("facts", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("violations") as b:
        b.drop_column("facts")
    with op.batch_alter_table("cameras") as b:
        b.drop_constraint(op.f("ck_cameras_scale_range"), type_="check")
        b.drop_constraint(op.f("ck_cameras_mixing_distance_range"), type_="check")
        for column in (
            "zones",
            "distance_scale",
            "mixing_distance_m",
            "uniform_enabled",
            "mixing_enabled",
        ):
            b.drop_column(column)
