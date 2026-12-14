"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.academic import AttendanceRecord, ClassSession, Course, Enrollment
from app.models.enums import (
    AttendanceStatus,
    CourseTypeEnum,
    GenderEnum,
    RoleEnum,
    SessionStatusEnum,
    ViolationStatus,
    ViolationType,
)
from app.models.user import User
from app.models.violation import Violation

__all__ = [
    "AttendanceRecord",
    "AttendanceStatus",
    "ClassSession",
    "Course",
    "CourseTypeEnum",
    "Enrollment",
    "GenderEnum",
    "RoleEnum",
    "SessionStatusEnum",
    "User",
    "Violation",
    "ViolationStatus",
    "ViolationType",
]
