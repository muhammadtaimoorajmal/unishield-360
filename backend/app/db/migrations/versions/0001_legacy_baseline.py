"""Legacy baseline: the prototype schema exactly as ``Base.metadata.create_all`` made it.

Databases created by the prototype (before migrations existed) are *stamped* at this
revision by ``app.db.migrate`` and then upgraded; new databases run it like any other
revision. Do not edit it: it must keep matching those existing databases.

Revision ID: 0001
Revises:
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("role", sa.String(), nullable=True),
        sa.Column("gender", sa.String(), nullable=True),
        sa.Column("student_roll_no", sa.String(), nullable=True),
        sa.Column("department", sa.String(), nullable=True),
        sa.Column("semester", sa.String(), nullable=True),
        sa.Column("section", sa.String(), nullable=True),
        sa.Column("face_encoding", sa.String(), nullable=True),
        sa.Column("enrollment_date", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_name", "users", ["name"])
    op.create_index("ix_users_student_roll_no", "users", ["student_roll_no"], unique=True)

    op.create_table(
        "courses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_code", sa.String(), nullable=True),
        sa.Column("name", sa.String(), nullable=True),
        sa.Column("type", sa.String(), nullable=True),
        sa.Column("gender_allocation", sa.String(), nullable=True),
        sa.Column("total_credit_hours", sa.Integer(), nullable=True),
        sa.Column("theory_credit_hours", sa.Integer(), nullable=True),
        sa.Column("lab_credit_hours", sa.Integer(), nullable=True),
        sa.Column("theory_weekly_hours", sa.Integer(), nullable=True),
        sa.Column("lab_weekly_hours", sa.Integer(), nullable=True),
        sa.Column("semester_weeks", sa.Integer(), nullable=True),
        sa.Column("semester_name", sa.String(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("instructor", sa.String(), nullable=True),
        sa.Column("theory_schedule", sa.JSON(), server_default="[]", nullable=True),
        sa.Column("lab_schedule", sa.JSON(), server_default="[]", nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_courses"),
    )
    op.create_index("ix_courses_id", "courses", ["id"])
    op.create_index("ix_courses_course_code", "courses", ["course_code"], unique=True)

    op.create_table(
        "violations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=True),
        sa.Column("type", sa.String(), nullable=True),
        sa.Column("camera_id", sa.String(), nullable=True),
        sa.Column("snapshot_path", sa.String(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("status", sa.String(), nullable=True),
        sa.Column("details", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_violations"),
    )
    op.create_index("ix_violations_id", "violations", ["id"])

    op.create_table(
        "enrollments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("enrolled_at", sa.DateTime(), nullable=True),
        sa.Column("enrollment_type", sa.String(), server_default="both", nullable=True),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name="fk_enrollments_student_id_users"
        ),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name="fk_enrollments_course_id_courses"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_enrollments"),
    )
    op.create_index("ix_enrollments_id", "enrollments", ["id"])

    op.create_table(
        "class_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=True),
        sa.Column("instructor_id", sa.Integer(), nullable=True),
        sa.Column("session_type", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=True),
        sa.Column("date", sa.Date(), nullable=True),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["course_id"], ["courses.id"], name="fk_class_sessions_course_id_courses"
        ),
        sa.ForeignKeyConstraint(
            ["instructor_id"], ["users.id"], name="fk_class_sessions_instructor_id_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_class_sessions"),
    )
    op.create_index("ix_class_sessions_id", "class_sessions", ["id"])

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(), nullable=True),
        sa.Column("absences_count", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["class_sessions.id"],
            name="fk_attendance_records_session_id_class_sessions",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["users.id"], name="fk_attendance_records_student_id_users"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_attendance_records"),
    )
    op.create_index("ix_attendance_records_id", "attendance_records", ["id"])


def downgrade() -> None:
    for table in (
        "attendance_records",
        "class_sessions",
        "enrollments",
        "violations",
        "courses",
        "users",
    ):
        op.drop_table(table)
