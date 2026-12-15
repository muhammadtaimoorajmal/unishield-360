"""Enrollment, class-session and attendance-record schemas."""

from __future__ import annotations

import datetime as dt
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import AttendanceStatus, EnrollmentType, SessionStatus, SessionType
from app.schemas.course import CourseRead
from app.schemas.user import UserRead


# --- Enrollment ------------------------------------------------------------
class EnrollmentBase(BaseModel):
    student_id: int
    course_id: int
    enrollment_type: EnrollmentType = EnrollmentType.BOTH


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
    student_name: str = Field(min_length=1, max_length=120)
    roll_no: str = Field(min_length=1, max_length=32)
    enrollment_type: EnrollmentType = EnrollmentType.BOTH


# --- Class session -----------------------------------------------------------
class ClassSessionBase(BaseModel):
    course_id: int
    # A faculty or admin user; optional until faculty are linked to courses (Module 21).
    instructor_id: int | None = None
    session_type: SessionType
    status: SessionStatus = SessionStatus.PENDING
    date: dt.date
    start_time: dt.time
    end_time: dt.time

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        return self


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
    status: AttendanceStatus = AttendanceStatus.UNMARKED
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
    #: Display label in English, e.g. "Database Systems (Theory)". Kept for API clients;
    #: localised clients build their own label from ``course_name`` and ``component``.
    course: str
    course_name: str
    #: The theory or lab part of a combined course; ``None`` for the whole course.
    component: SessionType | None = None
    course_code: str
    #: ``None`` when no instructor is assigned yet.
    instructor: str | None
    total_conducted: int
    attended: float
    absent: float
    percentage: float
    eligibility: str
    pending_sessions: int


class StudentRef(BaseModel):
    id: int
    name: str
    roll_no: str | None


class StudentSummary(BaseModel):
    student: StudentRef
    courses: list[CourseAttendanceSummary]
