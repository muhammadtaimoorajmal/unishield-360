from __future__ import annotations

from datetime import date, time
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import CourseType, GenderAllocation, Weekday


class ScheduleItem(BaseModel):
    """A weekly time slot, e.g. every Monday 08:00–11:00."""

    day_of_week: Weekday
    start_time: time
    end_time: time

    @field_validator("day_of_week", mode="before")
    @classmethod
    def _capitalise_day(cls, value: object) -> object:
        return value.strip().capitalize() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time")
        return self


class CourseFields(BaseModel):
    course_code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    type: CourseType = CourseType.THEORY
    gender_allocation: GenderAllocation = GenderAllocation.MIXED
    total_credit_hours: int = Field(default=3, ge=0)
    theory_credit_hours: int = Field(default=3, ge=0)
    lab_credit_hours: int = Field(default=0, ge=0)
    theory_weekly_hours: int = Field(default=3, ge=0)
    lab_weekly_hours: int = Field(default=0, ge=0)
    semester_weeks: int = Field(default=16, ge=1, le=52)
    theory_schedule: list[ScheduleItem] = Field(default_factory=list)
    lab_schedule: list[ScheduleItem] = Field(default_factory=list)


class CourseCreate(CourseFields):
    semester_name: str = Field(min_length=1, max_length=64)
    start_date: date
    instructor: str = Field(min_length=1, max_length=120)


class CourseRead(CourseFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    # Optional on read: courses created by the prototype may not have them.
    semester_name: str | None = None
    start_date: date | None = None
    instructor: str | None = None
