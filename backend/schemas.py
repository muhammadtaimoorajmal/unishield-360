from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, date, time
from models import RoleEnum, GenderEnum, CourseTypeEnum, SessionStatusEnum, AttendanceStatus, ViolationType, ViolationStatus

# --- USER SCHEMAS ---
class UserBase(BaseModel):
    name: str
    role: RoleEnum = RoleEnum.STUDENT
    gender: Optional[str] = None
    student_roll_no: Optional[str] = None
    department: Optional[str] = None
    semester: Optional[str] = None
    section: Optional[str] = None
    enrollment_type: Optional[str] = None

class ScheduleItem(BaseModel):
    day_of_week: str
    start_time: time
    end_time: time

class UserCreate(UserBase):
    pass

class User(UserBase):
    id: int
    enrollment_date: Optional[datetime] = None

    class Config:
        from_attributes = True

# --- COURSE SCHEMAS ---
class ScheduleItem(BaseModel):
    day_of_week: str
    start_time: time
    end_time: time

class CourseBase(BaseModel):
    course_code: str
    name: str
    type: CourseTypeEnum = CourseTypeEnum.THEORY
    gender_allocation: str = GenderEnum.MIXED
    total_credit_hours: int = 3
    theory_credit_hours: int = 3
    lab_credit_hours: int = 0
    theory_weekly_hours: int = 3
    lab_weekly_hours: int = 0
    semester_weeks: int = 16
    semester_name: str
    start_date: date
    instructor: str
    theory_schedule: List[ScheduleItem] = []
    lab_schedule: List[ScheduleItem] = []

class CourseCreate(CourseBase):
    pass

class Course(CourseBase):
    id: int

    class Config:
        from_attributes = True

# --- ENROLLMENT SCHEMAS ---
class EnrollmentBase(BaseModel):
    student_id: int
    course_id: int
    enrollment_type: str = "both"

class EnrollmentCreate(EnrollmentBase):
    pass

class Enrollment(EnrollmentBase):
    id: int
    enrolled_at: datetime
    student: Optional[User] = None
    course: Optional[Course] = None

    class Config:
        from_attributes = True

# --- CLASS SESSION SCHEMAS ---
class ClassSessionBase(BaseModel):
    course_id: int
    instructor_id: int
    session_type: str
    status: str = SessionStatusEnum.PENDING
    date: date
    start_time: time
    end_time: time

class ClassSessionCreate(ClassSessionBase):
    pass

class ClassSession(ClassSessionBase):
    id: int
    created_at: datetime
    course: Optional[Course] = None

    class Config:
        from_attributes = True

# --- ATTENDANCE RECORD SCHEMAS ---
class AttendanceRecordBase(BaseModel):
    session_id: int
    student_id: int
    status: str = AttendanceStatus.UNMARKED
    absences_count: float = 0.0

class AttendanceRecordCreate(AttendanceRecordBase):
    pass

class AttendanceRecord(AttendanceRecordBase):
    id: int
    student: Optional[User] = None

    class Config:
        from_attributes = True

# --- VIOLATION SCHEMAS ---
class ViolationBase(BaseModel):
    type: ViolationType
    camera_id: str
    snapshot_path: str
    confidence_score: float
    details: Optional[str] = None

class ViolationCreate(ViolationBase):
    pass

class Violation(ViolationBase):
    id: int
    timestamp: datetime
    status: ViolationStatus

    class Config:
        from_attributes = True
