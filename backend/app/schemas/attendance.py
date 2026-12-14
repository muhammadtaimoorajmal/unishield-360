"""Enrollment, class-session and attendance-record schemas."""

from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AttendanceStatus, SessionStatusEnum
from app.schemas.course import CourseRead
from app.schemas.user import UserRead


# --- Enrollment ------------------------------------------------------------
class EnrollmentBase(BaseModel):
    student_id: int
    course_id: int
    enrollment_type: str = "both"


class EnrollmentCreate(EnrollmentBase):
    pass


class EnrollmentRead(EnrollmentBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    enrolled_at: dt.datetime
    student: UserRead | None = None
    course: CourseRead | None = None


class AutoEnrollRequest(BaseModel):
    """Find-or-create a student by roll number and enroll them in a course."""

    course_id: int
    student_name: str = Field(min_length=1)
    roll_no: str = Field(min_length=1)
    enrollment_type: str = "both"


# --- Class session -----------------------------------------------------------
class ClassSessionBase(BaseModel):
    course_id: int
    instructor_id: int
    session_type: str
    status: str = SessionStatusEnum.PENDING.value
    date: dt.date
    start_time: dt.time
    end_time: dt.time


class ClassSessionCreate(ClassSessionBase):
    pass


class ClassSessionRead(ClassSessionBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: dt.datetime
    course: CourseRead | None = None


# --- Attendance record -------------------------------------------------------
class AttendanceRecordBase(BaseModel):
    session_id: int
    student_id: int
    status: str = AttendanceStatus.UNMARKED.value
    absences_count: float = 0.0


class AttendanceRecordRead(AttendanceRecordBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student: UserRead | None = None


class MarkAttendanceResponse(BaseModel):
    status: str = "success"
    record: AttendanceRecordRead


# --- Eligibility summary -----------------------------------------------------
class CourseAttendanceSummary(BaseModel):
    course: str
    course_code: str
    instructor: str
    total_conducted: int
    attended: float
    absent: float
    percentage: float
    eligibility: str
    pending_sessions: int


class StudentRef(BaseModel):
    id: int
    name: str | None
    roll_no: str | None


class StudentSummary(BaseModel):
    student: StudentRef
    courses: list[CourseAttendanceSummary]
