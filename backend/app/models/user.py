from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime, enum_column
from app.models.enums import Gender, Role

if TYPE_CHECKING:
    from app.models.academic import AttendanceRecord, ClassSession, Enrollment


class User(Base):
    """A student, faculty member or administrator."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    role: Mapped[Role] = mapped_column(enum_column(Role, "role"), default=Role.STUDENT, index=True)
    gender: Mapped[Gender | None] = mapped_column(enum_column(Gender, "gender"))

    # Student-specific fields
    student_roll_no: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    department: Mapped[str | None] = mapped_column(String(120))
    semester: Mapped[str | None] = mapped_column(String(32))
    section: Mapped[str | None] = mapped_column(String(32))

    # Reserved for face-recognition attendance (Modules 23–25); not used yet.
    face_encoding: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    enrollments: Mapped[list[Enrollment]] = relationship(
        back_populates="student", cascade="all, delete-orphan", passive_deletes=True
    )
    attendance_records: Mapped[list[AttendanceRecord]] = relationship(
        back_populates="student", cascade="all, delete-orphan", passive_deletes=True
    )
    taught_sessions: Mapped[list[ClassSession]] = relationship(
        back_populates="instructor", passive_deletes=True
    )
