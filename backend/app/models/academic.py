"""Courses, enrollments, class sessions and attendance records."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.models.enums import AttendanceStatus, CourseTypeEnum, GenderEnum, SessionStatusEnum

if TYPE_CHECKING:
    from app.models.user import User


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_code: Mapped[str | None] = mapped_column(String, index=True, unique=True)
    name: Mapped[str | None] = mapped_column(String)
    type: Mapped[str | None] = mapped_column(String, default=CourseTypeEnum.THEORY.value)
    gender_allocation: Mapped[str | None] = mapped_column(String, default=GenderEnum.MIXED.value)

    total_credit_hours: Mapped[int | None] = mapped_column(Integer, default=3)
    theory_credit_hours: Mapped[int | None] = mapped_column(Integer, default=3)
    lab_credit_hours: Mapped[int | None] = mapped_column(Integer, default=0)
    theory_weekly_hours: Mapped[int | None] = mapped_column(Integer, default=3)
    lab_weekly_hours: Mapped[int | None] = mapped_column(Integer, default=0)

    semester_weeks: Mapped[int | None] = mapped_column(Integer, default=16)
    semester_name: Mapped[str | None] = mapped_column(String)
    start_date: Mapped[dt.date | None] = mapped_column(Date)
    instructor: Mapped[str | None] = mapped_column(String)

    theory_schedule: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, default=list)
    lab_schedule: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, default=list)

    enrollments: Mapped[list[Enrollment]] = relationship(back_populates="course")
    sessions: Mapped[list[ClassSession]] = relationship(back_populates="course")


class Enrollment(Base):
    __tablename__ = "enrollments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"))
    enrollment_type: Mapped[str | None] = mapped_column(String, default="both")
    enrolled_at: Mapped[dt.datetime | None] = mapped_column(DateTime, default=utcnow)

    student: Mapped[User] = relationship(back_populates="enrollments")
    course: Mapped[Course] = relationship(back_populates="enrollments")


class ClassSession(Base):
    __tablename__ = "class_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id"))
    instructor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    session_type: Mapped[str | None] = mapped_column(String)
    status: Mapped[str | None] = mapped_column(String, default=SessionStatusEnum.PENDING.value)
    date: Mapped[dt.date | None] = mapped_column(Date)
    start_time: Mapped[dt.time | None] = mapped_column(Time)
    end_time: Mapped[dt.time | None] = mapped_column(Time)
    created_at: Mapped[dt.datetime | None] = mapped_column(DateTime, default=utcnow)

    course: Mapped[Course] = relationship(back_populates="sessions")
    instructor: Mapped[User | None] = relationship()
    attendance_records: Mapped[list[AttendanceRecord]] = relationship(back_populates="session")


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("class_sessions.id"))
    student_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str | None] = mapped_column(String, default=AttendanceStatus.UNMARKED.value)
    # Float allows half-absences in the future; currently always 0.0 or 1.0.
    absences_count: Mapped[float | None] = mapped_column(Float, default=0.0)

    session: Mapped[ClassSession] = relationship(back_populates="attendance_records")
    student: Mapped[User] = relationship(back_populates="attendance_records")
