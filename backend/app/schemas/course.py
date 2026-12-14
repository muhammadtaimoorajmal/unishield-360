from __future__ import annotations

from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CourseTypeEnum, GenderEnum


class ScheduleItem(BaseModel):
    day_of_week: str
    start_time: time
    end_time: time


class CourseBase(BaseModel):
    course_code: str
    name: str
    type: CourseTypeEnum = CourseTypeEnum.THEORY
    gender_allocation: str = GenderEnum.MIXED.value
    total_credit_hours: int = 3
    theory_credit_hours: int = 3
    lab_credit_hours: int = 0
    theory_weekly_hours: int = 3
    lab_weekly_hours: int = 0
    semester_weeks: int = Field(default=16, ge=1, le=52)
    semester_name: str
    start_date: date
    instructor: str
    theory_schedule: list[ScheduleItem] = Field(default_factory=list)
    lab_schedule: list[ScheduleItem] = Field(default_factory=list)


class CourseCreate(CourseBase):
    pass


class CourseRead(CourseBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
