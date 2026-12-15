from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Integer, String, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime, enum_column
from app.models.enums import Gender, Locale, Role

if TYPE_CHECKING:
    from app.models.academic import AttendanceRecord, ClassSession, Enrollment
    from app.models.auth import RefreshToken


class User(Base):
    """A person known to the institution. Users with an email and password can sign in."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    role: Mapped[Role] = mapped_column(enum_column(Role, "role"), default=Role.STUDENT, index=True)
    gender: Mapped[Gender | None] = mapped_column(enum_column(Gender, "gender"))

    # Sign-in. Users without a password (e.g. imported students) cannot log in.
    email: Mapped[str | None] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    #: Interface language the user chose; the web app follows it on every device.
    locale: Mapped[Locale] = mapped_column(
        enum_column(Locale, "locale"), default=Locale.EN, server_default=text("'en'")
    )

    # Student-specific fields
    student_roll_no: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    department: Mapped[str | None] = mapped_column(String(120))
    semester: Mapped[str | None] = mapped_column(String(32))
    section: Mapped[str | None] = mapped_column(String(32))

    # Reserved for face-recognition attendance (Modules 18–20); not used yet.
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
    refresh_tokens: Mapped[list[RefreshToken]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def can_sign_in(self) -> bool:
        return self.is_active and bool(self.email) and bool(self.password_hash)
