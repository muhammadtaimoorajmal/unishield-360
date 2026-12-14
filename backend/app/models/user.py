from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.models.enums import RoleEnum

if TYPE_CHECKING:
    from app.models.academic import AttendanceRecord, Enrollment


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str | None] = mapped_column(String, index=True)
    role: Mapped[str | None] = mapped_column(String, default=RoleEnum.STUDENT.value)
    gender: Mapped[str | None] = mapped_column(String, nullable=True)

    # Student-specific fields
    student_roll_no: Mapped[str | None] = mapped_column(
        String, unique=True, index=True, nullable=True
    )
    department: Mapped[str | None] = mapped_column(String, nullable=True)
    semester: Mapped[str | None] = mapped_column(String, nullable=True)
    section: Mapped[str | None] = mapped_column(String, nullable=True)

    # Reserved for face-recognition attendance (Modules 23–25); not used yet.
    face_encoding: Mapped[str | None] = mapped_column(String, nullable=True)
    enrollment_date: Mapped[datetime | None] = mapped_column(DateTime, default=utcnow)

    enrollments: Mapped[list[Enrollment]] = relationship(back_populates="student")
    attendance_records: Mapped[list[AttendanceRecord]] = relationship(back_populates="student")
