"""Courses, enrollments, class sessions and attendance records."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime, enum_column
from app.models.enums import (
    AttendanceStatus,
    CourseType,
    EnrollmentType,
    GenderAllocation,
    SessionStatus,
    SessionType,
)

if TYPE_CHECKING:
    from app.models.user import User


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint(
            "total_credit_hours >= 0 AND theory_credit_hours >= 0 AND lab_credit_hours >= 0"
            " AND theory_weekly_hours >= 0 AND lab_weekly_hours >= 0",
            name="hours_non_negative",
        ),
        CheckConstraint("semester_weeks BETWEEN 1 AND 52", name="semester_weeks_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    type: Mapped[CourseType] = mapped_column(
        enum_column(CourseType, "type"), default=CourseType.THEORY
    )
    gender_allocation: Mapped[GenderAllocation] = mapped_column(
        enum_column(GenderAllocation, "gender_allocation"), default=GenderAllocation.MIXED
    )

    total_credit_hours: Mapped[int] = mapped_column(Integer, default=3)
    theory_credit_hours: Mapped[int] = mapped_column(Integer, default=3)
    lab_credit_hours: Mapped[int] = mapped_column(Integer, default=0)
    theory_weekly_hours: Mapped[int] = mapped_column(Integer, default=3)
    lab_weekly_hours: Mapped[int] = mapped_column(Integer, default=0)

    semester_weeks: Mapped[int] = mapped_column(Integer, default=16)
    semester_name: Mapped[str | None] = mapped_column(String(64))
    start_date: Mapped[dt.date | None] = mapped_column(Date)
    instructor: Mapped[str | None] = mapped_column(String(120))

    theory_schedule: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    lab_schedule: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    enrollments: Mapped[list[Enrollment]] = relationship(
        back_populates="course", cascade="all, delete-orphan", passive_deletes=True
    )
    sessions: Mapped[list[ClassSession]] = relationship(
        back_populates="course", cascade="all, delete-orphan", passive_deletes=True
    )


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "course_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    enrollment_type: Mapped[EnrollmentType] = mapped_column(
        enum_column(EnrollmentType, "enrollment_type"), default=EnrollmentType.BOTH
    )
    enrolled_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    student: Mapped[User] = relationship(back_populates="enrollments")
    course: Mapped[Course] = relationship(back_populates="enrollments")


class ClassSession(Base):
    __tablename__ = "class_sessions"
    __table_args__ = (Index(None, "course_id", "date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    # The faculty member who teaches the session. Unset until faculty accounts are
    # linked to courses (Module 21); the course's ``instructor`` name is used meanwhile.
    instructor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    session_type: Mapped[SessionType] = mapped_column(enum_column(SessionType, "session_type"))
    status: Mapped[SessionStatus] = mapped_column(
        enum_column(SessionStatus, "status"), default=SessionStatus.PENDING
    )
    date: Mapped[dt.date] = mapped_column(Date)
    start_time: Mapped[dt.time] = mapped_column(Time)
    end_time: Mapped[dt.time] = mapped_column(Time)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    course: Mapped[Course] = relationship(back_populates="sessions")
    instructor: Mapped[User | None] = relationship(back_populates="taught_sessions")
    attendance_records: Mapped[list[AttendanceRecord]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id"),
        CheckConstraint("absences_count >= 0", name="absences_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("class_sessions.id", ondelete="CASCADE"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[AttendanceStatus] = mapped_column(
        enum_column(AttendanceStatus, "status"), default=AttendanceStatus.UNMARKED
    )
    # Float allows half-absences in the future; currently always 0.0 or 1.0.
    absences_count: Mapped[float] = mapped_column(Float, default=0.0)

    session: Mapped[ClassSession] = relationship(back_populates="attendance_records")
    student: Mapped[User] = relationship(back_populates="attendance_records")
