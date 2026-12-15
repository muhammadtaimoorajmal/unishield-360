"""Interface language per user.

* ``users.locale``: ``en`` (default) or ``ur``, with a CHECK constraint.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.add_column(
            sa.Column(
                "locale", sa.String(length=20), nullable=False, server_default=sa.text("'en'")
            )
        )
        b.create_check_constraint(op.f("ck_users_locale"), "locale IN ('en', 'ur')")


def downgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_constraint(op.f("ck_users_locale"), type_="check")
        b.drop_column("locale")
