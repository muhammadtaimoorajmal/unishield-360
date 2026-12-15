from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import EnrollmentType, Gender, Locale, Role


def _normalize_email(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


class UserBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    role: Role = Role.STUDENT
    gender: Gender | None = None
    email: EmailStr | None = Field(default=None, max_length=254)
    student_roll_no: str | None = Field(default=None, min_length=1, max_length=32)
    department: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=32)
    section: str | None = Field(default=None, max_length=32)

    _email = field_validator("email", mode="before")(_normalize_email)


class UserCreate(UserBase):
    """Create a user. Give an email and a password to let the user sign in."""

    password: str | None = Field(default=None, max_length=128)


class UserUpdate(BaseModel):
    """Partial update by an administrator. ``password`` sets a new password."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Role | None = None
    gender: Gender | None = None
    email: EmailStr | None = Field(default=None, max_length=254)
    student_roll_no: str | None = Field(default=None, min_length=1, max_length=32)
    department: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=32)
    section: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None
    password: str | None = Field(default=None, max_length=128)

    _email = field_validator("email", mode="before")(_normalize_email)


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool = True
    can_sign_in: bool = False
    locale: Locale = Locale.EN
    last_login_at: datetime | None = None
    created_at: datetime
    # Populated only by course-roster endpoints (theory / lab / both).
    enrollment_type: EnrollmentType | None = None
