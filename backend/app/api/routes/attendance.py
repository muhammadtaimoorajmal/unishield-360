"""Courses, enrollment, class sessions, attendance marking and eligibility."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import STAFF, CurrentUser, ensure_self_or_staff, require_roles
from app.db import get_db
from app.models import (
    AttendanceRecord,
    AttendanceStatus,
    ClassSession,
    Course,
    Enrollment,
    EnrollmentType,
    Role,
    SessionStatus,
    User,
)
from app.schemas import (
    AttendanceRecordRead,
    AutoEnrollRequest,
    ClassSessionCreate,
    ClassSessionRead,
    CourseCreate,
    CourseRead,
    EnrollmentCreate,
    EnrollmentRead,
    MarkAttendanceResponse,
    MessageResponse,
    StatusResponse,
    StudentSummary,
    UserRead,
)
from app.services import eligibility, timetable

router = APIRouter(prefix="/api/v1/attendance_module", tags=["Attendance"])
legacy_router = APIRouter(prefix="/api/v1/attendance", tags=["Attendance"])

# Course catalogue changes are administrative; day-to-day teaching work is staff work.
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
StaffUser = Annotated[User, Depends(require_roles(*STAFF))]


# --------------------------------------------------------------------------- helpers
def _get_or_404(db: Session, model: type, object_id: int, label: str) -> Any:
    instance = db.get(model, object_id)
    if instance is None:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    return instance


def _course_columns(payload: CourseCreate) -> dict[str, Any]:
    data = payload.model_dump()
    data["theory_schedule"] = [item.model_dump(mode="json") for item in payload.theory_schedule]
    data["lab_schedule"] = [item.model_dump(mode="json") for item in payload.lab_schedule]
    return data


# --------------------------------------------------------------------------- courses
@router.get("/courses", response_model=list[CourseRead], summary="List courses")
def list_courses(
    _: CurrentUser,
    db: Session = Depends(get_db),
) -> list[Course]:
    return db.query(Course).order_by(Course.id).all()


@router.post(
    "/courses",
    response_model=CourseRead,
    summary="Create a course and generate its semester timetable",
)
def create_course(
    _: AdminUser,
    payload: CourseCreate,
    db: Session = Depends(get_db),
) -> Course:
    course = Course(**_course_columns(payload))
    db.add(course)
    db.flush()
    db.add_all(timetable.build_sessions(course, payload.theory_schedule, payload.lab_schedule))
    db.commit()
    db.refresh(course)
    return course


@router.put(
    "/courses/{course_id}",
    response_model=CourseRead,
    summary="Update a course and regenerate its timetable",
    description=(
        "**Known limitation (audit A-02, fixed in Module 8):** all sessions and their "
        "attendance records are deleted and regenerated, so marked attendance is lost."
    ),
)
def update_course(
    _: AdminUser,
    course_id: int,
    payload: CourseCreate,
    db: Session = Depends(get_db),
) -> Course:
    course: Course = _get_or_404(db, Course, course_id, "Course")
    for key, value in _course_columns(payload).items():
        setattr(course, key, value)

    timetable.delete_course_sessions(db, course.id)
    sessions = timetable.build_sessions(course, payload.theory_schedule, payload.lab_schedule)
    db.add_all(sessions)
    db.flush()  # assign session IDs
    enrollments = db.query(Enrollment).filter(Enrollment.course_id == course.id).all()
    db.add_all(timetable.build_attendance_records(sessions, enrollments))
    db.commit()
    db.refresh(course)
    return course


@router.delete(
    "/courses/{course_id}",
    response_model=MessageResponse,
    summary="Delete a course with its enrollments, sessions and attendance",
)
def delete_course(
    _: AdminUser,
    course_id: int,
    db: Session = Depends(get_db),
) -> MessageResponse:
    course: Course = _get_or_404(db, Course, course_id, "Course")
    # Enrollments, sessions and attendance records go with it (ON DELETE CASCADE).
    db.delete(course)
    db.commit()
    return MessageResponse(message="Course deleted successfully")


# --------------------------------------------------------------------------- users
@router.get("/users", response_model=list[UserRead], summary="List users, optionally by role")
def list_users_by_role(
    _: StaffUser,
    role: Role | None = None,
    db: Session = Depends(get_db),
) -> list[User]:
    query = db.query(User)
    if role is not None:
        query = query.filter(User.role == role)
    return query.order_by(User.id).all()


# --------------------------------------------------------------------------- enrollment
def _enroll(
    db: Session, student_id: int, course_id: int, enrollment_type: EnrollmentType
) -> Enrollment:
    """Create an enrollment plus unmarked records for every matching existing session."""
    enrollment = Enrollment(
        student_id=student_id, course_id=course_id, enrollment_type=enrollment_type
    )
    db.add(enrollment)
    db.flush()
    sessions = db.query(ClassSession).filter(ClassSession.course_id == course_id).all()
    db.add_all(timetable.build_attendance_records(sessions, [enrollment]))
    db.commit()
    db.refresh(enrollment)
    return enrollment


def _ensure_not_enrolled(db: Session, student_id: int, course_id: int) -> None:
    existing = (
        db.query(Enrollment)
        .filter(Enrollment.student_id == student_id, Enrollment.course_id == course_id)
        .first()
    )
    if existing is not None:
        raise HTTPException(status_code=400, detail="Student already enrolled in this course")


@router.post(
    "/enrollments",
    response_model=EnrollmentRead,
    summary="Enroll an existing student in a course",
)
def enroll_student(
    _: StaffUser,
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
) -> Enrollment:
    _get_or_404(db, Course, payload.course_id, "Course")
    _get_or_404(db, User, payload.student_id, "Student")
    _ensure_not_enrolled(db, payload.student_id, payload.course_id)
    return _enroll(db, payload.student_id, payload.course_id, payload.enrollment_type)


@router.post(
    "/enrollments/auto",
    response_model=StatusResponse,
    summary="Find or create a student by roll number, then enroll them",
)
def auto_enroll_student(
    _: StaffUser,
    payload: AutoEnrollRequest,
    db: Session = Depends(get_db),
) -> StatusResponse:
    _get_or_404(db, Course, payload.course_id, "Course")
    student = db.query(User).filter(User.student_roll_no == payload.roll_no).first()
    if student is None:
        student = User(
            name=payload.student_name,
            student_roll_no=payload.roll_no,
            role=Role.STUDENT,
        )
        db.add(student)
        db.flush()
    _ensure_not_enrolled(db, student.id, payload.course_id)
    _enroll(db, student.id, payload.course_id, payload.enrollment_type)
    return StatusResponse(status="success")


@router.get(
    "/courses/{course_id}/students",
    response_model=list[UserRead],
    summary="Course roster with each student's enrollment type",
)
def list_enrolled_students(
    _: StaffUser,
    course_id: int,
    db: Session = Depends(get_db),
) -> list[UserRead]:
    enrollments = db.query(Enrollment).filter(Enrollment.course_id == course_id).all()
    return [
        UserRead.model_validate(e.student).model_copy(update={"enrollment_type": e.enrollment_type})
        for e in enrollments
    ]


@router.delete(
    "/enrollments/{course_id}/{student_id}",
    response_model=StatusResponse,
    summary="Remove a student from a course and delete their attendance for it",
)
def remove_enrollment(
    _: StaffUser,
    course_id: int,
    student_id: int,
    db: Session = Depends(get_db),
) -> StatusResponse:
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == student_id)
        .first()
    )
    if enrollment is None:
        raise HTTPException(status_code=404, detail="Enrollment not found")

    session_ids = [
        sid for (sid,) in db.query(ClassSession.id).filter(ClassSession.course_id == course_id)
    ]
    if session_ids:
        db.query(AttendanceRecord).filter(
            AttendanceRecord.student_id == student_id,
            AttendanceRecord.session_id.in_(session_ids),
        ).delete(synchronize_session=False)
    db.delete(enrollment)
    db.commit()
    return StatusResponse(
        status="success",
        message="Student enrollment and associated attendance records removed",
    )


# --------------------------------------------------------------------------- sessions
@router.post("/sessions", response_model=ClassSessionRead, summary="Create a single class session")
def create_session(
    _: StaffUser,
    payload: ClassSessionCreate,
    db: Session = Depends(get_db),
) -> ClassSession:
    _get_or_404(db, Course, payload.course_id, "Course")
    if payload.instructor_id is not None:
        instructor: User = _get_or_404(db, User, payload.instructor_id, "Instructor")
        if instructor.role not in (Role.FACULTY, Role.ADMIN):
            raise HTTPException(
                status_code=422, detail="instructor_id must refer to a faculty or admin user"
            )
    session = ClassSession(**payload.model_dump())
    db.add(session)
    db.flush()
    enrollments = db.query(Enrollment).filter(Enrollment.course_id == payload.course_id).all()
    db.add_all(timetable.build_attendance_records([session], enrollments))
    db.commit()
    db.refresh(session)
    return session


@router.get(
    "/courses/{course_id}/sessions",
    response_model=list[ClassSessionRead],
    summary="List a course's sessions, newest first",
)
def list_course_sessions(
    _: StaffUser,
    course_id: int,
    db: Session = Depends(get_db),
) -> list[ClassSession]:
    return (
        db.query(ClassSession)
        .filter(ClassSession.course_id == course_id)
        .order_by(ClassSession.date.desc(), ClassSession.start_time.desc())
        .all()
    )


@router.put(
    "/sessions/{session_id}/status",
    response_model=MessageResponse,
    summary="Mark a session pending or completed",
)
def update_session_status(
    _: StaffUser,
    session_id: int,
    status: SessionStatus = Query(...),
    db: Session = Depends(get_db),
) -> MessageResponse:
    session: ClassSession = _get_or_404(db, ClassSession, session_id, "Session")
    session.status = status
    db.commit()
    return MessageResponse(message=f"Session status updated to {status.value}")


# --------------------------------------------------------------------------- attendance
@router.get(
    "/sessions/{session_id}/attendance",
    response_model=list[AttendanceRecordRead],
    summary="Attendance register for a session",
)
def session_attendance(
    _: StaffUser,
    session_id: int,
    db: Session = Depends(get_db),
) -> list[AttendanceRecord]:
    return (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.session_id == session_id)
        .order_by(AttendanceRecord.id)
        .all()
    )


@router.put(
    "/attendance/{record_id}",
    response_model=MarkAttendanceResponse,
    summary="Mark one attendance record",
    description=(
        "The session is completed automatically once no record is left unmarked. "
        "Server-side locking of completed sessions arrives in Module 10."
    ),
)
def mark_attendance(
    _: StaffUser,
    record_id: int,
    status: AttendanceStatus = Query(...),
    db: Session = Depends(get_db),
) -> MarkAttendanceResponse:
    record: AttendanceRecord = _get_or_404(db, AttendanceRecord, record_id, "Record")
    record.status = status
    record.absences_count = 1.0 if status is AttendanceStatus.ABSENT else 0.0
    db.flush()

    session = record.session
    unmarked = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.session_id == session.id,
            AttendanceRecord.status == AttendanceStatus.UNMARKED,
        )
        .count()
    )
    if unmarked == 0 and session.status != SessionStatus.COMPLETED:
        session.status = SessionStatus.COMPLETED
    db.commit()
    db.refresh(record)
    return MarkAttendanceResponse(record=AttendanceRecordRead.model_validate(record))


@router.get(
    "/students/{student_id}/summary",
    response_model=StudentSummary,
    summary="Attendance percentage and exam eligibility per course",
)
def student_summary(
    user: CurrentUser,
    student_id: int,
    db: Session = Depends(get_db),
) -> StudentSummary:
    ensure_self_or_staff(user, student_id)
    student: User = _get_or_404(db, User, student_id, "Student")
    return eligibility.student_summary(db, student)


@legacy_router.get(
    "/{student_id}",
    response_model=list[AttendanceRecordRead],
    summary="All attendance records of a student",
)
def student_records(
    user: CurrentUser,
    student_id: int,
    db: Session = Depends(get_db),
) -> list[AttendanceRecord]:
    ensure_self_or_staff(user, student_id)
    return (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.student_id == student_id)
        .order_by(AttendanceRecord.id)
        .all()
    )
