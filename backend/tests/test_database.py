"""Migrations, constraints, legacy-database upgrade and column types."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError, StatementError

from app.core.config import Settings
from app.db.base import Base
from app.db.migrate import (
    LEGACY_BASELINE,
    current_revision,
    downgrade_database,
    head_revision,
    is_legacy_database,
    upgrade_database,
)
from app.db.session import build_engine, build_session_factory
from app.db.types import UTCDateTime
from app.main import create_app
from app.models import ClassSession, Course, Enrollment, Role, User

# The exact schema the prototype created with Base.metadata.create_all (plus the
# columns its ad-hoc migration script added), copied from a real prototype database.
PROTOTYPE_DDL = """
CREATE TABLE users (
    id INTEGER NOT NULL, name VARCHAR, role VARCHAR, gender VARCHAR,
    student_roll_no VARCHAR, department VARCHAR, semester VARCHAR, section VARCHAR,
    face_encoding VARCHAR, enrollment_date DATETIME, PRIMARY KEY (id));
CREATE INDEX ix_users_name ON users (name);
CREATE INDEX ix_users_id ON users (id);
CREATE UNIQUE INDEX ix_users_student_roll_no ON users (student_roll_no);
CREATE TABLE courses (
    id INTEGER NOT NULL, course_code VARCHAR, name VARCHAR, type VARCHAR,
    gender_allocation VARCHAR, total_credit_hours INTEGER, theory_credit_hours INTEGER,
    lab_credit_hours INTEGER, theory_weekly_hours INTEGER, lab_weekly_hours INTEGER,
    semester_weeks INTEGER, semester_name VARCHAR, start_date DATE, instructor VARCHAR,
    theory_schedule JSON DEFAULT '[]', lab_schedule JSON DEFAULT '[]', PRIMARY KEY (id));
CREATE INDEX ix_courses_id ON courses (id);
CREATE UNIQUE INDEX ix_courses_course_code ON courses (course_code);
CREATE TABLE violations (
    id INTEGER NOT NULL, timestamp DATETIME, type VARCHAR, camera_id VARCHAR,
    snapshot_path VARCHAR, confidence_score FLOAT, status VARCHAR, details VARCHAR,
    PRIMARY KEY (id));
CREATE INDEX ix_violations_id ON violations (id);
CREATE TABLE enrollments (
    id INTEGER NOT NULL, student_id INTEGER, course_id INTEGER, enrolled_at DATETIME,
    enrollment_type VARCHAR DEFAULT 'both', PRIMARY KEY (id),
    FOREIGN KEY(student_id) REFERENCES users (id),
    FOREIGN KEY(course_id) REFERENCES courses (id));
CREATE INDEX ix_enrollments_id ON enrollments (id);
CREATE TABLE class_sessions (
    id INTEGER NOT NULL, course_id INTEGER, instructor_id INTEGER, session_type VARCHAR,
    status VARCHAR, date DATE, start_time TIME, end_time TIME, created_at DATETIME,
    PRIMARY KEY (id),
    FOREIGN KEY(course_id) REFERENCES courses (id),
    FOREIGN KEY(instructor_id) REFERENCES users (id));
CREATE INDEX ix_class_sessions_id ON class_sessions (id);
CREATE TABLE attendance_records (
    id INTEGER NOT NULL, session_id INTEGER, student_id INTEGER, status VARCHAR,
    absences_count FLOAT, PRIMARY KEY (id),
    FOREIGN KEY(session_id) REFERENCES class_sessions (id),
    FOREIGN KEY(student_id) REFERENCES users (id));
CREATE INDEX ix_attendance_records_id ON attendance_records (id);
"""

# Messy data of the kinds found in (or allowed by) the prototype schema.
PROTOTYPE_DATA = """
INSERT INTO users VALUES (1, 'Student One', 'Student', 'Male', 'R-1', NULL, NULL, NULL, NULL,
                          '2026-06-17 18:26:40.523672');
INSERT INTO users VALUES (2, NULL, 'teacher', 'unknown', 'R-2', NULL, NULL, NULL, NULL, NULL);
INSERT INTO users VALUES (3, 'Dr. Faculty', 'faculty', ' female ', NULL, NULL, NULL, NULL, NULL,
                          NULL);
INSERT INTO courses VALUES (1, 'DS-103', 'Data Science', 'COMBINED', 'male', 4, 3, 1, 3, 3,
                            16, 'Fall', '2026-06-29', 'Mr. X', '[]', '[]');
INSERT INTO courses VALUES (2, NULL, NULL, 'seminar', NULL, NULL, -1, NULL, NULL, NULL,
                            99, NULL, NULL, NULL, NULL, NULL);
INSERT INTO enrollments VALUES (1, 1, 1, '2026-06-18 07:21:19', 'both');
INSERT INTO enrollments VALUES (2, 1, 1, '2026-06-18 07:22:00', 'theory');
INSERT INTO enrollments VALUES (3, 2, 1, NULL, 'Lab');
INSERT INTO enrollments VALUES (4, 99, 1, NULL, 'both');
INSERT INTO class_sessions VALUES (1, 1, 1, 'theory', 'pending', '2026-06-29',
                                   '08:00:00.000000', '11:00:00.000000', NULL);
INSERT INTO class_sessions VALUES (2, 1, 3, 'LAB', 'Completed', '2026-06-30',
                                   '14:00:00.000000', '17:00:00.000000', NULL);
INSERT INTO class_sessions VALUES (3, 1, NULL, 'workshop', 'pending', '2026-07-01',
                                   '08:00:00.000000', '09:00:00.000000', NULL);
INSERT INTO class_sessions VALUES (4, 77, NULL, 'theory', 'pending', '2026-07-02',
                                   '08:00:00.000000', '09:00:00.000000', NULL);
INSERT INTO attendance_records VALUES (1, 1, 1, 'Present', 0.0);
INSERT INTO attendance_records VALUES (2, 1, 1, 'absent', 1.0);
INSERT INTO attendance_records VALUES (3, 2, 2, 'excused', NULL);
INSERT INTO attendance_records VALUES (4, 3, 1, 'unmarked', 0.0);
INSERT INTO attendance_records VALUES (5, 151, 1, 'unmarked', 0.0);
INSERT INTO attendance_records VALUES (6, 2, 1, 'absent', NULL);
INSERT INTO violations VALUES (1, NULL, 'Uniform', NULL, 'a.jpg', 0.95, 'PENDING', NULL);
INSERT INTO violations VALUES (2, '2026-06-01 10:00:00', 'loitering', 'cam', NULL, 2.0,
                               'pending', NULL);
INSERT INTO violations VALUES (3, '2026-06-01 10:00:00', 'proximity', 'cam', NULL, 7.5,
                               'reviewed', NULL);
"""


@pytest.fixture
def memory_engine() -> Iterator[Engine]:
    engine = build_engine("sqlite://")
    yield engine
    engine.dispose()


@pytest.fixture
def migrated_engine(memory_engine: Engine) -> Engine:
    upgrade_database(memory_engine)
    return memory_engine


@pytest.fixture
def prototype_db(tmp_path: Path) -> Path:
    """A database file exactly like one created by the prototype, with messy data."""
    path = tmp_path / "prototype.db"
    connection = sqlite3.connect(path)
    connection.executescript(PROTOTYPE_DDL + PROTOTYPE_DATA)
    connection.commit()
    connection.close()
    return path


def schema_diff(engine: Engine) -> list[object]:
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return compare_metadata(context, Base.metadata)


def rows(engine: Engine, sql: str) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text(sql))]


CAMERA_ROW = {
    "key": "'gate'",
    "name": "'Gate'",
    "source": "'0'",
    "enabled": "1",
    "mirror": "0",
    "hfov_deg": "70",
    "mixing_enabled": "1",
    "uniform_enabled": "1",
    "mixing_distance_m": "5",
    "distance_scale": "1",
    "zones": "'[]'",
    "created_at": "'2026-01-01'",
    "updated_at": "'2026-01-01'",
}


def camera_insert(**values: str) -> str:
    """An INSERT of a valid camera row, with some columns replaced (SQL literals)."""
    row = {**CAMERA_ROW, **values}
    return "INSERT INTO cameras ({}) VALUES ({})".format(", ".join(row), ", ".join(row.values()))


POLICY_ROW = {
    "id": "1",
    "uniform_enabled": "1",
    "uniform_top": "'white shirt'",
    "uniform_bottoms": "'[\"black trousers\"]'",
    "uniform_threshold": "0.01",
    "mixing_enabled": "1",
    "mixing_min_seconds": "1",
    "clips_enabled": "1",
    "merge_minutes": "5",
    "retention_days": "90",
    "dismissed_retention_days": "7",
    "updated_at": "'2026-01-01'",
}


def policy_insert(**values: str) -> str:
    """An INSERT of a valid site policy row, with some columns replaced (SQL literals)."""
    row = {**POLICY_ROW, **values}
    return "INSERT INTO site_policies ({}) VALUES ({})".format(
        ", ".join(row), ", ".join(row.values())
    )


# --------------------------------------------------------------------------- fresh
def test_fresh_database_matches_models(migrated_engine: Engine) -> None:
    assert current_revision(migrated_engine) == head_revision()
    assert schema_diff(migrated_engine) == []


def test_upgrade_is_idempotent(migrated_engine: Engine) -> None:
    result = upgrade_database(migrated_engine)
    assert not result.changed
    assert result.backup_path is None


def test_downgrade_and_upgrade_round_trip(migrated_engine: Engine) -> None:
    downgrade_database(migrated_engine, LEGACY_BASELINE)
    assert current_revision(migrated_engine) == LEGACY_BASELINE
    columns = {c["name"] for c in sa.inspect(migrated_engine).get_columns("users")}
    assert "enrollment_date" in columns
    upgrade_database(migrated_engine)
    assert schema_diff(migrated_engine) == []


def test_sqlite_connection_pragmas(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'x.db').as_posix()}")
    try:
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
    finally:
        engine.dispose()


# --------------------------------------------------------------------------- legacy
def test_prototype_database_is_cleaned_and_upgraded(prototype_db: Path) -> None:
    engine = build_engine(f"sqlite:///{prototype_db.as_posix()}")
    try:
        assert is_legacy_database(engine)
        result = upgrade_database(engine)

        assert result.legacy_database
        assert result.current_revision == head_revision()
        assert result.backup_path is not None and result.backup_path.exists()
        assert schema_diff(engine) == []
        assert not is_legacy_database(engine)

        assert rows(engine, "SELECT id, name, role, gender FROM users ORDER BY id") == [
            (1, "Student One", "student", "male"),
            (2, "User 2", "student", None),
            (3, "Dr. Faculty", "faculty", "female"),
        ]
        assert rows(engine, "SELECT COUNT(*) FROM users WHERE created_at IS NULL") == [(0,)]

        courses = rows(
            engine,
            "SELECT id, course_code, name, type, gender_allocation, theory_credit_hours, "
            "semester_weeks, theory_schedule FROM courses ORDER BY id",
        )
        assert courses[0][:5] == (1, "DS-103", "Data Science", "combined", "male")
        assert courses[1] == (2, "COURSE-2", "COURSE-2", "theory", "mixed", 0, 52, "[]")

        # Duplicate enrollment collapsed to the oldest row; orphan removed.
        assert rows(
            engine, "SELECT id, student_id, enrollment_type FROM enrollments ORDER BY id"
        ) == [(1, 1, "both"), (3, 2, "lab")]

        # Session 3 (unknown type) and 4 (orphan course) are gone; the student
        # instructor reference is cleared while the faculty one is kept.
        assert rows(
            engine, "SELECT id, session_type, status, instructor_id FROM class_sessions"
        ) == [(1, "theory", "pending", None), (2, "lab", "completed", 3)]

        assert rows(
            engine,
            "SELECT id, session_id, student_id, status, absences_count "
            "FROM attendance_records ORDER BY id",
        ) == [
            (1, 1, 1, "present", 0.0),
            (3, 2, 2, "unmarked", 0.0),
            (6, 2, 1, "absent", 1.0),
        ]

        assert rows(
            engine, "SELECT id, type, camera_id, confidence_score, status FROM violations"
        ) == [(1, "uniform", "unknown", 0.95, "pending"), (3, "proximity", "cam", None, "pending")]
        assert rows(engine, "SELECT COUNT(*) FROM violations WHERE timestamp IS NULL") == [(0,)]
    finally:
        engine.dispose()


def test_upgrade_without_backup(prototype_db: Path) -> None:
    engine = build_engine(f"sqlite:///{prototype_db.as_posix()}")
    try:
        assert upgrade_database(engine, backup=False).backup_path is None
        assert list(prototype_db.parent.glob("*.bak-*")) == []
    finally:
        engine.dispose()


def test_new_database_file_is_not_backed_up(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'new.db').as_posix()}")
    try:
        assert upgrade_database(engine).backup_path is None
    finally:
        engine.dispose()


# --------------------------------------------------------------------------- constraints
def test_valid_policy_row_is_accepted_once(migrated_engine: Engine) -> None:
    with migrated_engine.begin() as connection:
        connection.execute(text(policy_insert()))
    with pytest.raises(IntegrityError), migrated_engine.begin() as connection:
        connection.execute(text(policy_insert()))


def test_valid_camera_row_is_accepted(migrated_engine: Engine) -> None:
    """The invalid-row cases below differ from this row in one column only."""
    with migrated_engine.begin() as connection:
        connection.execute(text(camera_insert()))


def test_cameras_registered_before_site_calibration_get_default_rules(
    migrated_engine: Engine,
) -> None:
    memory_engine = migrated_engine
    downgrade_database(memory_engine, "0006")
    with memory_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO cameras (key, name, source, enabled, mirror, hfov_deg, created_at, "
                "updated_at) VALUES ('gate', 'Gate', '0', 1, 0, 70, '2026-01-01', '2026-01-01')"
            )
        )
    upgrade_database(memory_engine)
    assert rows(
        memory_engine,
        "SELECT mixing_enabled, uniform_enabled, mixing_distance_m, distance_scale, zones "
        "FROM cameras",
    ) == [(1, 1, 5.0, 1.0, "[]")]
    assert schema_diff(memory_engine) == []


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO users (name, role, created_at) VALUES ('x', 'superuser', '2026-01-01')",
        "INSERT INTO users (name, role, gender, created_at) "
        "VALUES ('x', 'student', 'other', '2026-01-01')",
        "INSERT INTO users (role, created_at) VALUES ('student', '2026-01-01')",
        "INSERT INTO courses (course_code, name, type, gender_allocation, total_credit_hours, "
        "theory_credit_hours, lab_credit_hours, theory_weekly_hours, lab_weekly_hours, "
        "semester_weeks, theory_schedule, lab_schedule) "
        "VALUES ('C', 'n', 'theory', 'mixed', 3, 3, 0, 3, 0, 60, '[]', '[]')",
        "INSERT INTO enrollments (student_id, course_id, enrollment_type, enrolled_at) "
        "VALUES (999, 999, 'both', '2026-01-01')",
        "INSERT INTO violations (timestamp, type, camera_id, confidence_score, status, "
        "occurrences) VALUES ('2026-01-01', 'uniform', 'cam', 1.5, 'pending', 1)",
        "INSERT INTO violations (timestamp, type, camera_id, status, occurrences) "
        "VALUES ('2026-01-01', 'uniform', 'cam', 'pending', 0)",
        camera_insert(hfov_deg="5"),
        camera_insert(key="''"),
        camera_insert(mixing_distance_m="0.1"),
        camera_insert(distance_scale="9"),
        policy_insert(id="2"),
        policy_insert(uniform_threshold="0.5"),
        policy_insert(mixing_min_seconds="61"),
        policy_insert(uniform_top="'x'"),
        policy_insert(merge_minutes="61"),
        policy_insert(retention_days="0"),
        policy_insert(dismissed_retention_days="-1"),
        "INSERT INTO audit_events (action, created_at) VALUES ('camera_exploded', '2026-01-01')",
    ],
    ids=[
        "role",
        "gender",
        "name-null",
        "semester-weeks",
        "foreign-key",
        "confidence",
        "occurrences",
        "camera-hfov",
        "camera-key",
        "camera-mixing-distance",
        "camera-scale",
        "policy-second-row",
        "policy-threshold",
        "policy-min-seconds",
        "policy-top",
        "policy-merge",
        "policy-retention",
        "policy-dismissed-retention",
        "audit-action",
    ],
)
def test_database_rejects_invalid_rows(migrated_engine: Engine, sql: str) -> None:
    with pytest.raises(IntegrityError), migrated_engine.begin() as connection:
        connection.execute(text(sql))


def test_orm_rejects_unknown_enum_value(migrated_engine: Engine) -> None:
    with build_session_factory(migrated_engine)() as db:
        db.add(User(name="x", role="superuser"))
        with pytest.raises(StatementError):
            db.flush()


def _course(db_session: object, code: str = "C-1") -> Course:
    course = Course(course_code=code, name="Course")
    db_session.add(course)  # type: ignore[attr-defined]
    return course


def test_duplicate_enrollment_rejected(migrated_engine: Engine) -> None:
    with build_session_factory(migrated_engine)() as db:
        student = User(name="S")
        course = _course(db)
        db.add(student)
        db.flush()
        db.add_all([Enrollment(student_id=student.id, course_id=course.id) for _ in range(2)])
        with pytest.raises(IntegrityError):
            db.flush()


def test_deletes_cascade(migrated_engine: Engine) -> None:
    factory = build_session_factory(migrated_engine)
    with factory() as db:
        student = User(name="S")
        teacher = User(name="T", role=Role.FACULTY)
        course = _course(db)
        db.add_all([student, teacher])
        db.flush()
        session = ClassSession(
            course_id=course.id,
            instructor_id=teacher.id,
            session_type="theory",
            date=datetime(2026, 1, 5).date(),
            start_time=datetime(2026, 1, 5, 9).time(),
            end_time=datetime(2026, 1, 5, 10).time(),
        )
        db.add_all([session, Enrollment(student_id=student.id, course_id=course.id)])
        db.commit()
        db.delete(teacher)
        db.commit()
        db.expire_all()  # the factory keeps objects after commit; reload from the database
        assert db.get(ClassSession, session.id).instructor_id is None  # ON DELETE SET NULL
        db.delete(course)
        db.commit()

    counts = rows(
        migrated_engine,
        "SELECT (SELECT COUNT(*) FROM class_sessions), (SELECT COUNT(*) FROM enrollments)",
    )
    assert counts == [(0, 0)]


def test_future_batch_migrations_keep_check_constraints(migrated_engine: Engine) -> None:
    """SQLite rebuilds tables for most ALTERs; named CHECK constraints must survive."""
    with migrated_engine.connect() as connection:
        connection.connection.driver_connection.execute("PRAGMA foreign_keys=OFF")
        with connection.begin():
            operations = Operations(MigrationContext.configure(connection))
            with operations.batch_alter_table("users", recreate="always") as batch:
                batch.add_column(sa.Column("nickname", sa.String(30)))
        connection.connection.driver_connection.execute("PRAGMA foreign_keys=ON")
    with pytest.raises(IntegrityError), migrated_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO users (name, role, created_at) VALUES ('x', 'root', '2026-01-01')")
        )


# --------------------------------------------------------------------------- types
@pytest.mark.parametrize(
    ("given", "stored"),
    [
        (datetime(2026, 1, 1, 12, 0), datetime(2026, 1, 1, 12, 0)),
        (datetime(2026, 1, 1, 12, 0, tzinfo=UTC), datetime(2026, 1, 1, 12, 0)),
        (
            datetime(2026, 1, 1, 17, 0, tzinfo=timezone(timedelta(hours=5))),
            datetime(2026, 1, 1, 12, 0),
        ),
        (None, None),
    ],
)
def test_utc_datetime_bind(given: datetime | None, stored: datetime | None) -> None:
    assert UTCDateTime().process_bind_param(given, sa.engine.default.DefaultDialect()) == stored


def test_utc_datetime_result_is_aware() -> None:
    dialect = sa.engine.default.DefaultDialect()
    value = UTCDateTime().process_result_value(datetime(2026, 1, 1, 12), dialect)
    assert value == datetime(2026, 1, 1, 12, tzinfo=UTC)
    shifted = datetime(2026, 1, 1, 17, tzinfo=timezone(timedelta(hours=5)))
    assert UTCDateTime().process_result_value(shifted, dialect).tzinfo is UTC
    assert UTCDateTime().process_result_value(None, dialect) is None


# --------------------------------------------------------------------------- app
def test_app_reports_unmigrated_database(tmp_path: Path) -> None:
    settings = Settings(
        environment="test",
        database_url="sqlite://",
        media_dir=tmp_path / "media",
        camera_enabled=False,
        database_auto_migrate=False,
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    database = response.json()["components"]["database"]
    assert database["status"] == "down"
    assert "run migrations" in database["detail"]


def test_ready_reports_schema_revision(client: TestClient) -> None:
    database = client.get("/health/ready").json()["components"]["database"]
    assert database == {"status": "ok", "detail": f"schema {head_revision()}"}
