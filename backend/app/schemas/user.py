from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import RoleEnum


class UserBase(BaseModel):
    name: str
    role: RoleEnum = RoleEnum.STUDENT
    gender: str | None = None
    student_roll_no: str | None = None
    department: str | None = None
    semester: str | None = None
    section: str | None = None


class UserCreate(UserBase):
    """Payload for creating a user. Only real ``User`` columns are accepted."""


class UserRead(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    enrollment_date: datetime | None = None
    # Populated only by course-roster endpoints (theory / lab / both).
    enrollment_type: str | None = None
