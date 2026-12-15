"""Timetable generation: turn weekly schedule slots into dated class sessions."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import (
    AttendanceRecord,
    AttendanceStatus,
    ClassSession,
    Course,
    Enrollment,
    EnrollmentType,
    SessionStatus,
    SessionType,
)
from app.schemas.course import ScheduleItem


def build_sessions(
    course: Course,
    theory_schedule: Sequence[ScheduleItem],
    lab_schedule: Sequence[ScheduleItem],
) -> list[ClassSession]:
    """Create (unsaved) sessions for every theory and lab slot of the course.

    Weeks are counted from the Monday of the start week. Dates before the start date
    are skipped, so a semester starting mid-week has fewer sessions in its first week.
    Sessions have no ``instructor_id`` until faculty accounts are linked to courses
    (Module 21); the prototype pointed every session at user 1.
    """
    start: date | None = course.start_date
    if start is None or not course.semester_weeks:
        return []

    week_start = start - timedelta(days=start.weekday())
    sessions: list[ClassSession] = []
    for week in range(course.semester_weeks):
        for session_type, schedule in (
            (SessionType.THEORY, theory_schedule),
            (SessionType.LAB, lab_schedule),
        ):
            for slot in schedule:
                session_date = week_start + timedelta(weeks=week, days=slot.day_of_week.offset)
                if session_date < start:
                    continue
                sessions.append(
                    ClassSession(
                        course_id=course.id,
                        session_type=session_type,
                        status=SessionStatus.PENDING,
                        date=session_date,
                        start_time=slot.start_time,
                        end_time=slot.end_time,
                    )
                )
    return sessions


def enrollment_covers(enrollment_type: str, session_type: str) -> bool:
    """Whether a theory/lab/both enrollment includes a given session type."""
    return enrollment_type == EnrollmentType.BOTH or enrollment_type == session_type


def build_attendance_records(
    sessions: Iterable[ClassSession], enrollments: Iterable[Enrollment]
) -> list[AttendanceRecord]:
    """Unmarked attendance records for every (session, eligible enrollment) pair."""
    enrollments = list(enrollments)
    return [
        AttendanceRecord(
            session_id=session.id,
            student_id=enrollment.student_id,
            status=AttendanceStatus.UNMARKED,
            absences_count=0.0,
        )
        for session in sessions
        for enrollment in enrollments
        if enrollment_covers(enrollment.enrollment_type, session.session_type)
    ]


def delete_course_sessions(db: Session, course_id: int) -> None:
    """Delete every session of a course together with its attendance records."""
    session_ids = [
        sid for (sid,) in db.query(ClassSession.id).filter(ClassSession.course_id == course_id)
    ]
    if session_ids:
        db.query(AttendanceRecord).filter(AttendanceRecord.session_id.in_(session_ids)).delete(
            synchronize_session=False
        )
        db.query(ClassSession).filter(ClassSession.course_id == course_id).delete(
            synchronize_session=False
        )
