"""Domain enumerations.

Every value set below is enforced by the database through a CHECK constraint
(see ``app.db.types.enum_column``), and by the API through Pydantic validation.
Stored values are always lower case.
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    STUDENT = "student"
    FACULTY = "faculty"
    #: Campus security / discipline staff: live cameras and policy events.
    SECURITY = "security"
    ADMIN = "admin"
    #: The platform owner (the vendor or the institution's licence holder). Has every
    #: administrator permission and is the only role that can grant or revoke
    #: administrator and owner access.
    OWNER = "owner"

    @property
    def is_privileged(self) -> bool:
        """Administrator-level access (administrators and owners)."""
        return self in (Role.ADMIN, Role.OWNER)


class Locale(StrEnum):
    """Interface languages. UniShield 360 supports exactly these two."""

    EN = "en"
    #: Urdu, written right to left.
    UR = "ur"


class Gender(StrEnum):
    """Self-declared gender of a person, as recorded by the institution."""

    MALE = "male"
    FEMALE = "female"


class GenderAllocation(StrEnum):
    """Which students a course section is intended for."""

    MALE = "male"
    FEMALE = "female"
    MIXED = "mixed"


class CourseType(StrEnum):
    THEORY = "theory"
    LAB = "lab"
    COMBINED = "combined"


class EnrollmentType(StrEnum):
    """Which components of a course a student is enrolled in."""

    THEORY = "theory"
    LAB = "lab"
    BOTH = "both"


class SessionType(StrEnum):
    THEORY = "theory"
    LAB = "lab"


class SessionStatus(StrEnum):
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


class Weekday(StrEnum):
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"
    SATURDAY = "Saturday"
    SUNDAY = "Sunday"

    @property
    def offset(self) -> int:
        """Days after Monday (Monday = 0)."""
        return list(Weekday).index(self)
