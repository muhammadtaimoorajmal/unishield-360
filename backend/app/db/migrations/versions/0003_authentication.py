"""Authentication: sign-in fields, security role, refresh tokens, review audit.

* ``users``: ``email`` (unique), ``password_hash``, ``is_active``, ``last_login_at``;
  the ``role`` CHECK constraint gains ``security``.
* ``refresh_tokens``: hashed, rotating refresh tokens grouped by sign-in family.
* ``violations``: ``reviewed_by_id`` / ``reviewed_at``; snapshot paths are stored
  relative to the media directory (``violations/x.jpg`` instead of
  ``/static/violations/x.jpg``) now that evidence is served by an authenticated route.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES_BEFORE = ("student", "faculty", "admin")
ROLES_AFTER = ("student", "faculty", "security", "admin")


def _role_check(roles: Sequence[str]) -> str:
    return "role IN ({})".format(", ".join(f"'{role}'" for role in roles))


def upgrade() -> None:
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("family_id", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(op.f("ix_refresh_tokens_family_id"), "refresh_tokens", ["family_id"])
    op.create_index(op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"])

    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("email", sa.String(length=254), nullable=True))
        b.add_column(sa.Column("password_hash", sa.String(length=255), nullable=True))
        b.add_column(sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False))
        b.add_column(sa.Column("last_login_at", sa.DateTime(), nullable=True))
        b.create_index(op.f("ix_users_email"), ["email"], unique=True)
        b.drop_constraint(op.f("ck_users_role"), type_="check")
        b.create_check_constraint(op.f("ck_users_role"), _role_check(ROLES_AFTER))

    with op.batch_alter_table("violations") as b:
        b.add_column(sa.Column("reviewed_by_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("reviewed_at", sa.DateTime(), nullable=True))
        b.create_foreign_key(
            op.f("fk_violations_reviewed_by_id_users"),
            "users",
            ["reviewed_by_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.execute(
        "UPDATE violations SET snapshot_path = SUBSTR(snapshot_path, 9) "
        "WHERE snapshot_path LIKE '/static/%'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE violations SET snapshot_path = '/static/' || snapshot_path "
        "WHERE snapshot_path IS NOT NULL AND snapshot_path NOT LIKE '/%'"
    )
    with op.batch_alter_table("violations") as b:
        b.drop_constraint(op.f("fk_violations_reviewed_by_id_users"), type_="foreignkey")
        b.drop_column("reviewed_at")
        b.drop_column("reviewed_by_id")

    # Security officers cannot exist under the old role set; they become students
    # with sign-in disabled by the column removal below.
    op.execute("UPDATE users SET role = 'student' WHERE role = 'security'")
    with op.batch_alter_table("users") as b:
        b.drop_constraint(op.f("ck_users_role"), type_="check")
        b.create_check_constraint(op.f("ck_users_role"), _role_check(ROLES_BEFORE))
        b.drop_index(op.f("ix_users_email"))
        b.drop_column("last_login_at")
        b.drop_column("is_active")
        b.drop_column("password_hash")
        b.drop_column("email")

    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_index(op.f("ix_refresh_tokens_family_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
