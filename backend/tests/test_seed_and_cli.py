from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select

from app.db.__main__ import main
from app.db.migrate import head_revision, upgrade_database
from app.db.seed import SeedError, clear_all, is_empty, seed_demo_data
from app.db.session import build_engine, build_session_factory
from app.models import AttendanceRecord, AttendanceStatus, ClassSession, Course, Role, User
from app.services.eligibility import student_summary

TODAY = date(2026, 12, 15)  # a Tuesday


@pytest.fixture
def engine() -> Engine:
    engine = build_engine("sqlite://")
    upgrade_database(engine)
    yield engine
    engine.dispose()


def test_seed_creates_a_half_finished_semester(engine: Engine) -> None:
    with build_session_factory(engine)() as db:
        summary = seed_demo_data(db, today=TODAY, students=20)

        assert summary.users == 26  # owner + admin + 3 faculty + security + 20 students
        roles = Counter(db.scalars(select(User.role)))
        assert roles == {
            Role.STUDENT: 20,
            Role.FACULTY: 3,
            Role.SECURITY: 1,
            Role.ADMIN: 1,
            Role.OWNER: 1,
        }
        assert all(
            roll.startswith("DEMO-")
            for roll in db.scalars(select(User.student_roll_no).where(User.role == Role.STUDENT))
        )

        courses = db.scalars(select(Course)).all()
        assert {c.course_code for c in courses} == {"CS-301", "CS-305", "CS-310"}
        assert all(c.start_date.weekday() == 0 and c.start_date < TODAY for c in courses)

        # Every past session is completed and fully marked; future ones are untouched.
        sessions = db.scalars(select(ClassSession)).all()
        assert summary.sessions == len(sessions) == 96
        assert all(s.instructor_id is not None for s in sessions)
        for session in sessions:
            statuses = {r.status for r in session.attendance_records}
            if session.date < TODAY:
                assert session.status == "completed"
                assert AttendanceStatus.UNMARKED not in statuses
            else:
                assert session.status == "pending"
                assert statuses <= {AttendanceStatus.UNMARKED}

        total = db.scalar(select(func.count()).select_from(AttendanceRecord))
        assert summary.attendance_records == total

        # Every eligibility band is represented, with most students eligible.
        labels = Counter(
            component.eligibility
            for student in db.scalars(select(User).where(User.role == Role.STUDENT))
            for component in student_summary(db, student).courses
        )
        assert set(labels) == {"Eligible", "At Risk", "Not Eligible"}
        assert labels["Eligible"] > labels["At Risk"] + labels["Not Eligible"]


def test_seed_is_deterministic(engine: Engine) -> None:
    other = build_engine("sqlite://")
    upgrade_database(other)
    try:
        results = []
        for target in (engine, other):
            with build_session_factory(target)() as db:
                seed_demo_data(db, today=TODAY, students=10, seed=7)
                results.append(
                    [
                        (r.session_id, r.student_id, r.status)
                        for r in db.scalars(select(AttendanceRecord).order_by(AttendanceRecord.id))
                    ]
                )
        assert results[0] == results[1]
    finally:
        other.dispose()


def test_seed_refuses_existing_data(engine: Engine) -> None:
    with build_session_factory(engine)() as db:
        db.add(User(name="Real person"))
        db.commit()
        with pytest.raises(SeedError):
            seed_demo_data(db, today=TODAY)
        clear_all(db)
        assert is_empty(db)
        seed_demo_data(db, today=TODAY, students=1)


def test_seed_validates_student_count(engine: Engine) -> None:
    with build_session_factory(engine)() as db, pytest.raises(ValueError):
        seed_demo_data(db, students=0)


def test_cli_status_upgrade_and_seed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"

    assert main(["--database-url", url, "status"]) == 0
    assert "upgrade needed" in capsys.readouterr().out

    assert main(["--database-url", url, "upgrade"]) == 0
    assert f"-> {head_revision()}" in capsys.readouterr().out

    assert main(["--database-url", url, "status"]) == 0
    assert "up to date" in capsys.readouterr().out

    assert main(["--database-url", url, "seed", "--students", "5"]) == 0
    assert "seeded   : 11 users" in capsys.readouterr().out

    assert main(["--database-url", url, "seed"]) == 1
    assert "--reset" in capsys.readouterr().err

    assert main(["--database-url", url, "seed", "--reset", "--students", "3"]) == 0
    output = capsys.readouterr().out
    assert "backup" in output and "seeded   : 9 users" in output
    assert len(list(tmp_path.glob("cli.db.bak-*"))) == 1
