from __future__ import annotations

from datetime import date, time

import pytest

from app.models import ClassSession, Course, Enrollment
from app.schemas import ScheduleItem
from app.services.eligibility import eligibility_label
from app.services.timetable import build_attendance_records, build_sessions, enrollment_covers


def slot(day: str) -> ScheduleItem:
    return ScheduleItem(day_of_week=day, start_time=time(9), end_time=time(10))


def test_build_sessions_counts_and_types() -> None:
    course = Course(id=1, start_date=date(2026, 1, 5), semester_weeks=4)
    built = build_sessions(course, [slot("Monday"), slot("Wednesday")], [slot("Friday")])
    assert len(built) == 12
    assert sum(s.session_type == "lab" for s in built) == 4
    assert all(s.course_id == 1 and s.status == "pending" for s in built)


def test_build_sessions_unknown_day_falls_back_to_monday() -> None:
    course = Course(id=1, start_date=date(2026, 1, 5), semester_weeks=1)
    (only,) = build_sessions(course, [slot("Funday")], [])
    assert only.date == date(2026, 1, 5)


def test_build_sessions_without_start_date() -> None:
    assert (
        build_sessions(Course(id=1, start_date=None, semester_weeks=16), [slot("Monday")], []) == []
    )


@pytest.mark.parametrize(
    ("enrollment", "session", "expected"),
    [
        ("both", "theory", True),
        ("both", "lab", True),
        ("theory", "theory", True),
        ("theory", "lab", False),
        ("lab", "theory", False),
    ],
)
def test_enrollment_covers(enrollment: str, session: str, expected: bool) -> None:
    assert enrollment_covers(enrollment, session) is expected


def test_build_attendance_records() -> None:
    sessions = [ClassSession(id=10, session_type="theory"), ClassSession(id=11, session_type="lab")]
    enrollments = [
        Enrollment(student_id=1, enrollment_type="both"),
        Enrollment(student_id=2, enrollment_type="lab"),
    ]
    records = build_attendance_records(sessions, enrollments)
    assert sorted((r.session_id, r.student_id) for r in records) == [(10, 1), (11, 1), (11, 2)]
    assert {r.status for r in records} == {"unmarked"}


@pytest.mark.parametrize(
    ("percentage", "label"),
    [
        (0, "Not Eligible"),
        (64.99, "Not Eligible"),
        (65, "At Risk"),
        (74.99, "At Risk"),
        (75, "Eligible"),
        (100, "Eligible"),
    ],
)
def test_eligibility_bands(percentage: float, label: str) -> None:
    assert eligibility_label(percentage) == label
