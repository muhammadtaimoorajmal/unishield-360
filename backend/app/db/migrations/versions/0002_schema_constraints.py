"""Schema v2: clean legacy data, then enforce integrity in the database.

Data clean-up (irreversible, every change is logged with a row count):

* enum-like columns are trimmed and lower-cased; unknown values fall back to the
  column default (``users.gender`` becomes NULL). Sessions with an unknown session
  type and violations with an unknown type cannot be interpreted and are deleted.
* required values are back-filled (names, course codes, hours, timestamps).
* orphaned rows (pointing at deleted sessions, students or courses) are deleted, and
  duplicate enrollments and attendance records are collapsed to the oldest row.
* ``class_sessions.instructor_id`` is cleared where it pointed at a non-faculty user
  (the prototype hard-coded user 1).

Schema changes:

* NOT NULL on required columns, explicit string lengths;
* CHECK constraints for every enum column and for numeric ranges;
* UNIQUE (student_id, course_id) on enrollments and (session_id, student_id) on
  attendance records;
* foreign keys with ``ON DELETE CASCADE`` (``SET NULL`` for the session instructor);
* indexes for the real query patterns; redundant ``ix_<table>_id`` indexes dropped;
* ``users.enrollment_date`` renamed to ``created_at``.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

logger = logging.getLogger("unishield.migrations")

# Frozen copy of the naming convention (migrations must not depend on app code that
# may change later). Used to give the prototype's unnamed foreign keys a name.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ENUM = sa.String(20)

# table, column, allowed values, replacement for anything else (None = NULL)
ENUM_COLUMNS: list[tuple[str, str, tuple[str, ...], str | None]] = [
    ("users", "role", ("student", "faculty", "admin"), "student"),
    ("users", "gender", ("male", "female"), None),
    ("courses", "type", ("theory", "lab", "combined"), "theory"),
    ("courses", "gender_allocation", ("male", "female", "mixed"), "mixed"),
    ("enrollments", "enrollment_type", ("theory", "lab", "both"), "both"),
    ("class_sessions", "status", ("pending", "completed"), "pending"),
    ("attendance_records", "status", ("present", "absent", "leave", "unmarked"), "unmarked"),
    ("violations", "status", ("pending", "confirmed", "dismissed"), "pending"),
]
SESSION_TYPES = ("theory", "lab")
VIOLATION_TYPES = ("uniform", "proximity")


def _in(values: Sequence[str]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _check(column: str, values: Sequence[str]) -> str:
    return f"{column} IN ({_in(values)})"


def _execute(description: str, sql: str) -> None:
    result = op.get_bind().execute(sa.text(sql))
    if result.rowcount and result.rowcount > 0:
        logger.info("Data clean-up: %s (%d rows)", description, result.rowcount)


# --------------------------------------------------------------------------- data
def _clean_data() -> None:
    sqlite = op.get_bind().dialect.name == "sqlite"
    now = "CURRENT_TIMESTAMP" if sqlite else "(now() AT TIME ZONE 'utc')"

    # Enum-like text: normalise case, then replace unknown values.
    for table, column, allowed, fallback in ENUM_COLUMNS:
        _execute(
            f"normalised {table}.{column}",
            f"UPDATE {table} SET {column} = LOWER(TRIM({column})) "
            f"WHERE {column} IS NOT NULL AND {column} <> LOWER(TRIM({column}))",
        )
        replacement = "NULL" if fallback is None else f"'{fallback}'"
        null_clause = "" if fallback is None else f"{column} IS NULL OR "
        _execute(
            f"replaced unknown {table}.{column} with {replacement}",
            f"UPDATE {table} SET {column} = {replacement} "
            f"WHERE {null_clause}{column} NOT IN ({_in(allowed)})",
        )
    _execute(
        "normalised class_sessions.session_type",
        "UPDATE class_sessions SET session_type = LOWER(TRIM(session_type)) "
        "WHERE session_type IS NOT NULL AND session_type <> LOWER(TRIM(session_type))",
    )
    _execute(
        "normalised violations.type",
        "UPDATE violations SET type = LOWER(TRIM(type)) "
        "WHERE type IS NOT NULL AND type <> LOWER(TRIM(type))",
    )

    # Sessions that cannot be scheduled or interpreted, and their attendance.
    invalid_sessions = (
        "SELECT id FROM class_sessions WHERE course_id IS NULL "
        "OR course_id NOT IN (SELECT id FROM courses) "
        "OR date IS NULL OR start_time IS NULL OR end_time IS NULL "
        f"OR session_type IS NULL OR session_type NOT IN ({_in(SESSION_TYPES)})"
    )
    _execute(
        "deleted attendance of invalid or orphaned sessions",
        f"DELETE FROM attendance_records WHERE session_id IN ({invalid_sessions})",
    )
    _execute(
        "deleted invalid or orphaned class sessions",
        f"DELETE FROM class_sessions WHERE id IN ({invalid_sessions})",
    )
    _execute(
        "deleted violations of unknown type",
        f"DELETE FROM violations WHERE type IS NULL OR type NOT IN ({_in(VIOLATION_TYPES)})",
    )

    # Orphans and duplicates.
    _execute(
        "deleted orphaned attendance records",
        "DELETE FROM attendance_records WHERE session_id IS NULL OR student_id IS NULL "
        "OR session_id NOT IN (SELECT id FROM class_sessions) "
        "OR student_id NOT IN (SELECT id FROM users)",
    )
    _execute(
        "deleted duplicate attendance records",
        "DELETE FROM attendance_records WHERE id NOT IN "
        "(SELECT MIN(id) FROM attendance_records GROUP BY session_id, student_id)",
    )
    _execute(
        "deleted orphaned enrollments",
        "DELETE FROM enrollments WHERE student_id IS NULL OR course_id IS NULL "
        "OR student_id NOT IN (SELECT id FROM users) "
        "OR course_id NOT IN (SELECT id FROM courses)",
    )
    _execute(
        "deleted duplicate enrollments",
        "DELETE FROM enrollments WHERE id NOT IN "
        "(SELECT MIN(id) FROM enrollments GROUP BY student_id, course_id)",
    )
    _execute(
        "cleared session instructors that are not faculty or admin users",
        "UPDATE class_sessions SET instructor_id = NULL WHERE instructor_id IS NOT NULL "
        "AND instructor_id NOT IN "
        "(SELECT id FROM users WHERE role IN ('faculty', 'admin'))",
    )

    # Required values.
    _execute(
        "named users without a name",
        "UPDATE users SET name = 'User ' || CAST(id AS VARCHAR) "
        "WHERE name IS NULL OR TRIM(name) = ''",
    )
    _execute(
        "gave courses without a code a placeholder code",
        "UPDATE courses SET course_code = 'COURSE-' || CAST(id AS VARCHAR) "
        "WHERE course_code IS NULL OR TRIM(course_code) = ''",
    )
    _execute(
        "named courses without a name",
        "UPDATE courses SET name = course_code WHERE name IS NULL OR TRIM(name) = ''",
    )
    for column, default in (
        ("total_credit_hours", 3),
        ("theory_credit_hours", 3),
        ("lab_credit_hours", 0),
        ("theory_weekly_hours", 3),
        ("lab_weekly_hours", 0),
    ):
        _execute(
            f"defaulted missing courses.{column}",
            f"UPDATE courses SET {column} = {default} WHERE {column} IS NULL",
        )
        _execute(
            f"clamped negative courses.{column}",
            f"UPDATE courses SET {column} = 0 WHERE {column} < 0",
        )
    _execute(
        "defaulted missing courses.semester_weeks",
        "UPDATE courses SET semester_weeks = 16 WHERE semester_weeks IS NULL",
    )
    _execute(
        "clamped courses.semester_weeks to 1..52",
        "UPDATE courses SET semester_weeks = CASE WHEN semester_weeks < 1 THEN 1 ELSE 52 END "
        "WHERE semester_weeks < 1 OR semester_weeks > 52",
    )
    for column in ("theory_schedule", "lab_schedule"):
        _execute(
            f"defaulted missing courses.{column}",
            f"UPDATE courses SET {column} = '[]' WHERE {column} IS NULL",
        )
    for table, column in (
        ("users", "enrollment_date"),
        ("enrollments", "enrolled_at"),
        ("class_sessions", "created_at"),
        ("violations", "timestamp"),
    ):
        _execute(
            f"back-filled missing {table}.{column}",
            f"UPDATE {table} SET {column} = {now} WHERE {column} IS NULL",
        )
    _execute(
        "derived missing attendance_records.absences_count",
        "UPDATE attendance_records SET absences_count = "
        "CASE WHEN status = 'absent' THEN 1.0 ELSE 0.0 END "
        "WHERE absences_count IS NULL OR absences_count < 0",
    )
    _execute(
        "set unknown violation camera ids",
        "UPDATE violations SET camera_id = 'unknown' WHERE camera_id IS NULL",
    )
    _execute(
        "cleared out-of-range violation confidence scores",
        "UPDATE violations SET confidence_score = NULL "
        "WHERE confidence_score < 0 OR confidence_score > 1",
    )


# --------------------------------------------------------------------------- schema
def upgrade() -> None:
    _clean_data()

    with op.batch_alter_table("users", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_users_id")
        b.alter_column("name", existing_type=sa.String(), type_=sa.String(120), nullable=False)
        b.alter_column("role", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.alter_column("gender", existing_type=sa.String(), type_=ENUM)
        b.alter_column("student_roll_no", existing_type=sa.String(), type_=sa.String(32))
        b.alter_column("department", existing_type=sa.String(), type_=sa.String(120))
        b.alter_column("semester", existing_type=sa.String(), type_=sa.String(32))
        b.alter_column("section", existing_type=sa.String(), type_=sa.String(32))
        b.alter_column(
            "enrollment_date",
            new_column_name="created_at",
            existing_type=sa.DateTime(),
            nullable=False,
        )
        b.create_check_constraint(
            op.f("ck_users_role"), _check("role", ("student", "faculty", "admin"))
        )
        b.create_check_constraint(op.f("ck_users_gender"), _check("gender", ("male", "female")))
        b.create_index(op.f("ix_users_role"), ["role"])

    with op.batch_alter_table("courses", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_courses_id")
        b.alter_column(
            "course_code", existing_type=sa.String(), type_=sa.String(32), nullable=False
        )
        b.alter_column("name", existing_type=sa.String(), type_=sa.String(200), nullable=False)
        b.alter_column("type", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.alter_column("gender_allocation", existing_type=sa.String(), type_=ENUM, nullable=False)
        for column in (
            "total_credit_hours",
            "theory_credit_hours",
            "lab_credit_hours",
            "theory_weekly_hours",
            "lab_weekly_hours",
            "semester_weeks",
        ):
            b.alter_column(column, existing_type=sa.Integer(), nullable=False)
        b.alter_column("semester_name", existing_type=sa.String(), type_=sa.String(64))
        b.alter_column("instructor", existing_type=sa.String(), type_=sa.String(120))
        for column in ("theory_schedule", "lab_schedule"):
            b.alter_column(
                column,
                existing_type=sa.JSON(),
                nullable=False,
                server_default=None,
                existing_server_default="[]",
            )
        b.create_check_constraint(
            op.f("ck_courses_type"), _check("type", ("theory", "lab", "combined"))
        )
        b.create_check_constraint(
            op.f("ck_courses_gender_allocation"),
            _check("gender_allocation", ("male", "female", "mixed")),
        )
        b.create_check_constraint(
            op.f("ck_courses_hours_non_negative"),
            "total_credit_hours >= 0 AND theory_credit_hours >= 0 AND lab_credit_hours >= 0"
            " AND theory_weekly_hours >= 0 AND lab_weekly_hours >= 0",
        )
        b.create_check_constraint(
            op.f("ck_courses_semester_weeks_range"), "semester_weeks BETWEEN 1 AND 52"
        )

    with op.batch_alter_table("enrollments", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_enrollments_id")
        b.drop_constraint(op.f("fk_enrollments_student_id_users"), type_="foreignkey")
        b.drop_constraint(op.f("fk_enrollments_course_id_courses"), type_="foreignkey")
        b.alter_column("student_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column("course_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column(
            "enrollment_type",
            existing_type=sa.String(),
            type_=ENUM,
            nullable=False,
            server_default=None,
            existing_server_default="both",
        )
        b.alter_column("enrolled_at", existing_type=sa.DateTime(), nullable=False)
        b.create_foreign_key(
            op.f("fk_enrollments_student_id_users"),
            "users",
            ["student_id"],
            ["id"],
            ondelete="CASCADE",
        )
        b.create_foreign_key(
            op.f("fk_enrollments_course_id_courses"),
            "courses",
            ["course_id"],
            ["id"],
            ondelete="CASCADE",
        )
        b.create_unique_constraint(
            op.f("uq_enrollments_student_id_course_id"), ["student_id", "course_id"]
        )
        b.create_check_constraint(
            op.f("ck_enrollments_enrollment_type"),
            _check("enrollment_type", ("theory", "lab", "both")),
        )
        b.create_index(op.f("ix_enrollments_course_id"), ["course_id"])

    with op.batch_alter_table("class_sessions", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_class_sessions_id")
        b.drop_constraint(op.f("fk_class_sessions_course_id_courses"), type_="foreignkey")
        b.drop_constraint(op.f("fk_class_sessions_instructor_id_users"), type_="foreignkey")
        b.alter_column("course_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column("session_type", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.alter_column("status", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.alter_column("date", existing_type=sa.Date(), nullable=False)
        b.alter_column("start_time", existing_type=sa.Time(), nullable=False)
        b.alter_column("end_time", existing_type=sa.Time(), nullable=False)
        b.alter_column("created_at", existing_type=sa.DateTime(), nullable=False)
        b.create_foreign_key(
            op.f("fk_class_sessions_course_id_courses"),
            "courses",
            ["course_id"],
            ["id"],
            ondelete="CASCADE",
        )
        b.create_foreign_key(
            op.f("fk_class_sessions_instructor_id_users"),
            "users",
            ["instructor_id"],
            ["id"],
            ondelete="SET NULL",
        )
        b.create_check_constraint(
            op.f("ck_class_sessions_session_type"), _check("session_type", SESSION_TYPES)
        )
        b.create_check_constraint(
            op.f("ck_class_sessions_status"), _check("status", ("pending", "completed"))
        )
        b.create_index(op.f("ix_class_sessions_course_id_date"), ["course_id", "date"])
        b.create_index(op.f("ix_class_sessions_instructor_id"), ["instructor_id"])

    with op.batch_alter_table("attendance_records", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_attendance_records_id")
        b.drop_constraint(
            op.f("fk_attendance_records_session_id_class_sessions"), type_="foreignkey"
        )
        b.drop_constraint(op.f("fk_attendance_records_student_id_users"), type_="foreignkey")
        b.alter_column("session_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column("student_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column("status", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.alter_column("absences_count", existing_type=sa.Float(), nullable=False)
        b.create_foreign_key(
            op.f("fk_attendance_records_session_id_class_sessions"),
            "class_sessions",
            ["session_id"],
            ["id"],
            ondelete="CASCADE",
        )
        b.create_foreign_key(
            op.f("fk_attendance_records_student_id_users"),
            "users",
            ["student_id"],
            ["id"],
            ondelete="CASCADE",
        )
        b.create_unique_constraint(
            op.f("uq_attendance_records_session_id_student_id"), ["session_id", "student_id"]
        )
        b.create_check_constraint(
            op.f("ck_attendance_records_status"),
            _check("status", ("present", "absent", "leave", "unmarked")),
        )
        b.create_check_constraint(
            op.f("ck_attendance_records_absences_non_negative"), "absences_count >= 0"
        )
        b.create_index(op.f("ix_attendance_records_student_id"), ["student_id"])

    with op.batch_alter_table("violations", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_violations_id")
        b.alter_column("timestamp", existing_type=sa.DateTime(), nullable=False)
        b.alter_column("type", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.alter_column("camera_id", existing_type=sa.String(), type_=sa.String(64), nullable=False)
        b.alter_column("snapshot_path", existing_type=sa.String(), type_=sa.String(255))
        b.alter_column("status", existing_type=sa.String(), type_=ENUM, nullable=False)
        b.create_check_constraint(op.f("ck_violations_type"), _check("type", VIOLATION_TYPES))
        b.create_check_constraint(
            op.f("ck_violations_status"), _check("status", ("pending", "confirmed", "dismissed"))
        )
        b.create_check_constraint(
            op.f("ck_violations_confidence_range"),
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
        )
        b.create_index(op.f("ix_violations_timestamp"), ["timestamp"])
        b.create_index(op.f("ix_violations_status_timestamp"), ["status", "timestamp"])


def downgrade() -> None:
    """Restore the legacy schema shape. The data clean-up itself is not reverted."""
    with op.batch_alter_table("violations", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_violations_status_timestamp")
        b.drop_index("ix_violations_timestamp")
        for name in ("confidence_range", "status", "type"):
            b.drop_constraint(op.f(f"ck_violations_{name}"), type_="check")
        b.alter_column("timestamp", existing_type=sa.DateTime(), nullable=True)
        b.alter_column("type", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.alter_column("camera_id", existing_type=sa.String(64), type_=sa.String(), nullable=True)
        b.alter_column("snapshot_path", existing_type=sa.String(255), type_=sa.String())
        b.alter_column("status", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.create_index("ix_violations_id", ["id"])

    with op.batch_alter_table("attendance_records", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_attendance_records_student_id")
        b.drop_constraint(op.f("ck_attendance_records_absences_non_negative"), type_="check")
        b.drop_constraint(op.f("ck_attendance_records_status"), type_="check")
        b.drop_constraint(op.f("uq_attendance_records_session_id_student_id"), type_="unique")
        b.drop_constraint(
            op.f("fk_attendance_records_session_id_class_sessions"), type_="foreignkey"
        )
        b.drop_constraint(op.f("fk_attendance_records_student_id_users"), type_="foreignkey")
        b.alter_column("session_id", existing_type=sa.Integer(), nullable=True)
        b.alter_column("student_id", existing_type=sa.Integer(), nullable=True)
        b.alter_column("status", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.alter_column("absences_count", existing_type=sa.Float(), nullable=True)
        b.create_foreign_key(
            op.f("fk_attendance_records_session_id_class_sessions"),
            "class_sessions",
            ["session_id"],
            ["id"],
        )
        b.create_foreign_key(
            op.f("fk_attendance_records_student_id_users"), "users", ["student_id"], ["id"]
        )
        b.create_index("ix_attendance_records_id", ["id"])

    with op.batch_alter_table("class_sessions", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_class_sessions_instructor_id")
        b.drop_index("ix_class_sessions_course_id_date")
        b.drop_constraint(op.f("ck_class_sessions_status"), type_="check")
        b.drop_constraint(op.f("ck_class_sessions_session_type"), type_="check")
        b.drop_constraint(op.f("fk_class_sessions_course_id_courses"), type_="foreignkey")
        b.drop_constraint(op.f("fk_class_sessions_instructor_id_users"), type_="foreignkey")
        b.alter_column("course_id", existing_type=sa.Integer(), nullable=True)
        b.alter_column("session_type", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.alter_column("status", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.alter_column("date", existing_type=sa.Date(), nullable=True)
        b.alter_column("start_time", existing_type=sa.Time(), nullable=True)
        b.alter_column("end_time", existing_type=sa.Time(), nullable=True)
        b.alter_column("created_at", existing_type=sa.DateTime(), nullable=True)
        b.create_foreign_key(
            op.f("fk_class_sessions_course_id_courses"), "courses", ["course_id"], ["id"]
        )
        b.create_foreign_key(
            op.f("fk_class_sessions_instructor_id_users"), "users", ["instructor_id"], ["id"]
        )
        b.create_index("ix_class_sessions_id", ["id"])

    with op.batch_alter_table("enrollments", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_enrollments_course_id")
        b.drop_constraint(op.f("ck_enrollments_enrollment_type"), type_="check")
        b.drop_constraint(op.f("uq_enrollments_student_id_course_id"), type_="unique")
        b.drop_constraint(op.f("fk_enrollments_student_id_users"), type_="foreignkey")
        b.drop_constraint(op.f("fk_enrollments_course_id_courses"), type_="foreignkey")
        b.alter_column("student_id", existing_type=sa.Integer(), nullable=True)
        b.alter_column("course_id", existing_type=sa.Integer(), nullable=True)
        b.alter_column(
            "enrollment_type",
            existing_type=ENUM,
            type_=sa.String(),
            nullable=True,
            server_default="both",
        )
        b.alter_column("enrolled_at", existing_type=sa.DateTime(), nullable=True)
        b.create_foreign_key(
            op.f("fk_enrollments_student_id_users"), "users", ["student_id"], ["id"]
        )
        b.create_foreign_key(
            op.f("fk_enrollments_course_id_courses"), "courses", ["course_id"], ["id"]
        )
        b.create_index("ix_enrollments_id", ["id"])

    with op.batch_alter_table("courses", naming_convention=NAMING_CONVENTION) as b:
        for name in ("semester_weeks_range", "hours_non_negative", "gender_allocation", "type"):
            b.drop_constraint(op.f(f"ck_courses_{name}"), type_="check")
        b.alter_column("course_code", existing_type=sa.String(32), type_=sa.String(), nullable=True)
        b.alter_column("name", existing_type=sa.String(200), type_=sa.String(), nullable=True)
        b.alter_column("type", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.alter_column("gender_allocation", existing_type=ENUM, type_=sa.String(), nullable=True)
        for column in (
            "total_credit_hours",
            "theory_credit_hours",
            "lab_credit_hours",
            "theory_weekly_hours",
            "lab_weekly_hours",
            "semester_weeks",
        ):
            b.alter_column(column, existing_type=sa.Integer(), nullable=True)
        b.alter_column("semester_name", existing_type=sa.String(64), type_=sa.String())
        b.alter_column("instructor", existing_type=sa.String(120), type_=sa.String())
        for column in ("theory_schedule", "lab_schedule"):
            b.alter_column(column, existing_type=sa.JSON(), nullable=True, server_default="[]")
        b.create_index("ix_courses_id", ["id"])

    with op.batch_alter_table("users", naming_convention=NAMING_CONVENTION) as b:
        b.drop_index("ix_users_role")
        b.drop_constraint(op.f("ck_users_gender"), type_="check")
        b.drop_constraint(op.f("ck_users_role"), type_="check")
        b.alter_column(
            "created_at",
            new_column_name="enrollment_date",
            existing_type=sa.DateTime(),
            nullable=True,
        )
        b.alter_column("name", existing_type=sa.String(120), type_=sa.String(), nullable=True)
        b.alter_column("role", existing_type=ENUM, type_=sa.String(), nullable=True)
        b.alter_column("gender", existing_type=ENUM, type_=sa.String())
        b.alter_column("student_roll_no", existing_type=sa.String(32), type_=sa.String())
        b.alter_column("department", existing_type=sa.String(120), type_=sa.String())
        b.alter_column("semester", existing_type=sa.String(32), type_=sa.String())
        b.alter_column("section", existing_type=sa.String(32), type_=sa.String())
        b.create_index("ix_users_id", ["id"])
