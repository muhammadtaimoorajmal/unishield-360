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
from app.models.policy import SITE_POLICY_ID, SitePolicy
from app.models.user import User
from app.models.violation import Violation

__all__ = [
    "SITE_POLICY_ID",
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
    "SitePolicy",
    "User",
    "Violation",
    "ViolationStatus",
    "ViolationType",
    "Weekday",
]
