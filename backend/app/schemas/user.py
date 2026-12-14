from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import EnrollmentType, Gender, Role


class UserBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    role: Role = Role.STUDENT
    gender: Gender | None = None
    student_roll_no: str | None = Field(default=None, min_length=1, max_length=32)
    department: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=32)
    section: str | None = Field(default=None, max_length=32)


class UserCreate(UserBase):
    """Payload for creating a user. Only real ``User`` columns are accepted."""


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    # Populated only by course-roster endpoints (theory / lab / both).
    enrollment_type: EnrollmentType | None = None
