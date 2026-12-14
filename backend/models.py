from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Enum, Date, Time, JSON
from sqlalchemy.orm import relationship
import enum
from datetime import datetime
from database import Base

class RoleEnum(str, enum.Enum):
    STUDENT = "student"
    ADMIN = "admin"
    FACULTY = "faculty"

class GenderEnum(str, enum.Enum):
    MALE = "Male"
    FEMALE = "Female"
    MIXED = "Mixed"

class CourseTypeEnum(str, enum.Enum):
    THEORY = "theory"
    LAB = "lab"
    COMBINED = "combined"

class SessionStatusEnum(str, enum.Enum):
    PENDING = "pending"
    COMPLETED = "completed"

class AttendanceStatus(str, enum.Enum):
    PRESENT = "present"
    ABSENT = "absent"
    LEAVE = "leave"
    UNMARKED = "unmarked"

class ViolationType(str, enum.Enum):
    UNIFORM = "uniform"
    PROXIMITY = "proximity"

class ViolationStatus(str, enum.Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    role = Column(String, default=RoleEnum.STUDENT)
    
    # Common fields
    gender = Column(String, nullable=True)
    
    # Student specific fields
    student_roll_no = Column(String, unique=True, index=True, nullable=True)
    department = Column(String, nullable=True)
    semester = Column(String, nullable=True)
    section = Column(String, nullable=True)
    
    face_encoding = Column(String, nullable=True)
    enrollment_date = Column(DateTime, default=datetime.utcnow)

    # Relationships
    enrollments = relationship("Enrollment", back_populates="student")
    attendance_records = relationship("AttendanceRecord", back_populates="student")

class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    course_code = Column(String, index=True, unique=True)
    name = Column(String)
    type = Column(String, default=CourseTypeEnum.THEORY)
    gender_allocation = Column(String, default=GenderEnum.MIXED)
    
    total_credit_hours = Column(Integer, default=3)
    theory_credit_hours = Column(Integer, default=3)
    lab_credit_hours = Column(Integer, default=0)
    
    theory_weekly_hours = Column(Integer, default=3)
    lab_weekly_hours = Column(Integer, default=0)
    
    semester_weeks = Column(Integer, default=16)
    semester_name = Column(String) # e.g. "SPRING 2026"
    start_date = Column(Date)
    
    instructor = Column(String) # Storing instructor as simple string based on new requirements
    
    theory_schedule = Column(JSON, default=list)
    lab_schedule = Column(JSON, default=list)

    enrollments = relationship("Enrollment", back_populates="course")
    sessions = relationship("ClassSession", back_populates="course")

class Enrollment(Base):
    __tablename__ = "enrollments"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id"))
    course_id = Column(Integer, ForeignKey("courses.id"))
    enrollment_type = Column(String, default="both") # "theory", "lab", "both"
    enrolled_at = Column(DateTime, default=datetime.utcnow)

    student = relationship("User", back_populates="enrollments")
    course = relationship("Course", back_populates="enrollments")

class ClassSession(Base):
    __tablename__ = "class_sessions"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"))
    instructor_id = Column(Integer, ForeignKey("users.id"))
    
    session_type = Column(String) # "theory" or "lab"
    status = Column(String, default=SessionStatusEnum.PENDING)
    
    date = Column(Date)
    start_time = Column(Time)
    end_time = Column(Time)
    
    created_at = Column(DateTime, default=datetime.utcnow)

    course = relationship("Course", back_populates="sessions")
    instructor = relationship("User")
    attendance_records = relationship("AttendanceRecord", back_populates="session")

class AttendanceRecord(Base):
    __tablename__ = "attendance_records"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("class_sessions.id"))
    student_id = Column(Integer, ForeignKey("users.id"))
    
    status = Column(String, default=AttendanceStatus.UNMARKED)
    absences_count = Column(Float, default=0.0) # Float in case of half-absences, though usually 1.0 or 0.0

    session = relationship("ClassSession", back_populates="attendance_records")
    student = relationship("User", back_populates="attendance_records")

class Violation(Base):
    __tablename__ = "violations"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    type = Column(String) # uniform or proximity
    camera_id = Column(String)
    snapshot_path = Column(String)
    confidence_score = Column(Float)
    status = Column(String, default=ViolationStatus.PENDING)
    details = Column(String, nullable=True)
