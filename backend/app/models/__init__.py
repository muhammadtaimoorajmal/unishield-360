"""ORM models. Importing this package registers every table on ``Base.metadata``."""

from app.models.academic import AttendanceRecord, ClassSession, Course, Enrollment
from app.models.audit import AuditAction, AuditEvent
from app.models.auth import RefreshToken
from app.models.camera import Camera
from app.models.enums import (
    AttendanceStatus,
    CourseType,
    EnrollmentType,
    Gender,
    GenderAllocation,
    Role,
    SessionStatus,
    SessionType,
    ViolationStatus,
    ViolationType,
    Weekday,
)
from app.models.user import User
from app.models.violation import Violation

__all__ = [
    "AttendanceRecord",
    "AttendanceStatus",
    "AuditAction",
    "AuditEvent",
    "Camera",
    "ClassSession",
    "Course",
    "CourseType",
    "Enrollment",
    "EnrollmentType",
    "Gender",
    "GenderAllocation",
    "RefreshToken",
    "Role",
    "SessionStatus",
    "SessionType",
    "User",
    "Violation",
    "ViolationStatus",
    "ViolationType",
    "Weekday",
]
