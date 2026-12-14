"""Domain enumerations.

The values are stored as plain strings in the current schema. Database-level
enforcement arrives with the schema redesign in Module 3.
"""

from enum import StrEnum


class RoleEnum(StrEnum):
    STUDENT = "student"
    ADMIN = "admin"
    FACULTY = "faculty"


class GenderEnum(StrEnum):
    MALE = "Male"
    FEMALE = "Female"
    MIXED = "Mixed"


class CourseTypeEnum(StrEnum):
    THEORY = "theory"
    LAB = "lab"
    COMBINED = "combined"


class SessionStatusEnum(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LEAVE = "leave"
    UNMARKED = "unmarked"


class ViolationType(StrEnum):
    UNIFORM = "uniform"
    PROXIMITY = "proximity"


class ViolationStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
