"""Attendance percentage and exam-eligibility calculation.

Behaviour is preserved from the prototype. Known defects, fixed in Modules 23–24:

* records still ``unmarked`` inside a completed session count as attended;
* only the status ``absent`` adds an absence, so ``leave`` and unknown statuses count
  as attended;
* the eligibility bands are <65 % "Not Eligible", 65–75 % "At Risk", ≥75 % "Eligible".
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AttendanceRecord, ClassSession, Course, Enrollment, User
from app.models.enums import CourseType, EnrollmentType, SessionStatus, SessionType
from app.schemas.attendance import CourseAttendanceSummary, StudentRef, StudentSummary

ELIGIBLE_THRESHOLD = 75.0
AT_RISK_THRESHOLD = 65.0


def eligibility_label(percentage: float) -> str:
    if percentage < AT_RISK_THRESHOLD:
        return "Not Eligible"
    if percentage < ELIGIBLE_THRESHOLD:
        return "At Risk"
    return "Eligible"


def _component_summary(
    db: Session,
    student_id: int,
    course: Course,
    label: str,
    code: str,
    session_type: SessionType | None,
) -> CourseAttendanceSummary:
    completed_query = db.query(ClassSession).filter(
        ClassSession.course_id == course.id,
        ClassSession.status == SessionStatus.COMPLETED,
    )
    pending_query = db.query(ClassSession).filter(
        ClassSession.course_id == course.id,
        ClassSession.status == SessionStatus.PENDING,
    )
    if session_type:
        completed_query = completed_query.filter(ClassSession.session_type == session_type)
        pending_query = pending_query.filter(ClassSession.session_type == session_type)

    completed_ids = [s.id for s in completed_query.all()]
    total_conducted = len(completed_ids)

    absences = 0.0
    if completed_ids:
        records = (
            db.query(AttendanceRecord)
            .filter(
                AttendanceRecord.student_id == student_id,
                AttendanceRecord.session_id.in_(completed_ids),
            )
            .all()
        )
        absences = sum(r.absences_count or 0.0 for r in records)

    attended = total_conducted - absences
    percentage = (attended / total_conducted * 100) if total_conducted > 0 else 100.0

    return CourseAttendanceSummary(
        course=label,
        course_name=course.name,
        component=session_type,
        course_code=code,
        instructor=course.instructor or None,
        total_conducted=total_conducted,
        attended=attended,
        absent=absences,
        percentage=percentage,
        eligibility=eligibility_label(percentage),
        pending_sessions=pending_query.count(),
    )


def student_summary(db: Session, student: User) -> StudentSummary:
    """Attendance summary for every course (and theory/lab component) of a student."""
    courses: list[CourseAttendanceSummary] = []
    enrollments = db.query(Enrollment).filter(Enrollment.student_id == student.id).all()

    for enrollment in enrollments:
        course = enrollment.course
        name, code = course.name, course.course_code
        if course.type == CourseType.COMBINED:
            if enrollment.enrollment_type in (EnrollmentType.BOTH, EnrollmentType.THEORY):
                courses.append(
                    _component_summary(
                        db, student.id, course, f"{name} (Theory)", f"{code}-T", SessionType.THEORY
                    )
                )
            if enrollment.enrollment_type in (EnrollmentType.BOTH, EnrollmentType.LAB):
                courses.append(
                    _component_summary(
                        db, student.id, course, f"{name} (Lab)", f"{code}-L", SessionType.LAB
                    )
                )
        else:
            courses.append(_component_summary(db, student.id, course, name, code, None))

    return StudentSummary(
        student=StudentRef(id=student.id, name=student.name, roll_no=student.student_roll_no),
        courses=courses,
    )
