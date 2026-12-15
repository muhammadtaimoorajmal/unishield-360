"""Synthetic demo data.

Creates a realistic, entirely fictional semester so the system can be demonstrated
without real student data: an administrator, faculty members, students with
``DEMO-`` roll numbers, three courses with generated timetables, enrollments, and
marked attendance for every session that has already taken place.

Five demo accounts can sign in, all with the password :data:`DEMO_PASSWORD`:
``owner@example.edu`` (platform owner), ``admin@example.edu``, ``faculty@example.edu``,
``security@example.edu`` and ``student@example.edu`` (roll number ``DEMO-001``).
They are for demonstrations only; never seed a production database.

The output is deterministic for a given ``today`` and ``seed``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    AttendanceRecord,
    AttendanceStatus,
    ClassSession,
    Course,
    CourseType,
    Enrollment,
    EnrollmentType,
    Gender,
    GenderAllocation,
    RefreshToken,
    Role,
    SessionStatus,
    User,
    Violation,
)
from app.schemas.course import ScheduleItem
from app.services import timetable

DEFAULT_STUDENTS = 40
DEFAULT_SEED = 360
SEMESTER_WEEKS = 16
#: Password of every demo account. Public by design: demo data only.
DEMO_PASSWORD = "UniShield-Demo-2026"
DEMO_DOMAIN = "example.edu"
WEEKS_ELAPSED = 8

MALE_NAMES = [
    "Ahmed", "Ali", "Bilal", "Daniyal", "Farhan", "Hamza", "Haris", "Imran", "Junaid",
    "Kamran", "Moiz", "Omar", "Rehan", "Saad", "Talha", "Usman", "Waleed", "Zain",
]  # fmt: skip
FEMALE_NAMES = [
    "Aiman", "Alishba", "Areeba", "Ayesha", "Eman", "Fatima", "Hania", "Hira", "Iqra",
    "Laiba", "Maryam", "Mehwish", "Noor", "Rabia", "Sana", "Sara", "Zainab", "Zoya",
]  # fmt: skip
LAST_NAMES = [
    "Ahmad", "Akhtar", "Aslam", "Butt", "Chaudhry", "Farooq", "Hussain", "Iqbal", "Javed",
    "Khan", "Malik", "Mirza", "Nawaz", "Qureshi", "Raza", "Rehman", "Shah", "Sheikh",
]  # fmt: skip


class SeedError(RuntimeError):
    """Raised when seeding would mix demo data with existing data."""


@dataclass(frozen=True)
class SeedSummary:
    users: int
    courses: int
    enrollments: int
    sessions: int
    attendance_records: int
    marked_records: int
    #: (role, email) of every account that can sign in with DEMO_PASSWORD.
    accounts: tuple[tuple[str, str], ...] = ()


def _slot(day: str, start: time, end: time) -> ScheduleItem:
    return ScheduleItem.model_validate({"day_of_week": day, "start_time": start, "end_time": end})


def _name(rng: random.Random, gender: Gender, used: set[str]) -> str:
    first_names = MALE_NAMES if gender is Gender.MALE else FEMALE_NAMES
    while True:
        name = f"{rng.choice(first_names)} {rng.choice(LAST_NAMES)}"
        if name not in used:
            used.add(name)
            return name


def _attendance_propensity(rng: random.Random) -> float:
    """Most students attend reliably, some are at risk, a few fall below the threshold."""
    band = rng.random()
    if band < 0.7:
        return rng.uniform(0.85, 0.98)
    if band < 0.9:
        return rng.uniform(0.70, 0.85)
    return rng.uniform(0.50, 0.70)


def is_empty(db: Session) -> bool:
    return all(
        db.scalar(select(func.count()).select_from(model)) == 0
        for model in (User, Course, Violation)
    )


def clear_all(db: Session) -> None:
    """Delete every row (children first). Used by ``seed --reset``."""
    for model in (
        RefreshToken,
        AttendanceRecord,
        ClassSession,
        Enrollment,
        Course,
        Violation,
        User,
    ):
        db.query(model).delete(synchronize_session=False)
    db.flush()


def seed_demo_data(
    db: Session,
    *,
    today: date | None = None,
    students: int = DEFAULT_STUDENTS,
    seed: int = DEFAULT_SEED,
    demo_accounts: bool = True,
) -> SeedSummary:
    """Populate an empty database with a fictional, half-finished semester."""
    if not is_empty(db):
        raise SeedError("The database already contains data; seed an empty database instead.")
    if not 1 <= students <= 500:
        raise ValueError("students must be between 1 and 500")

    rng = random.Random(seed)
    today = today or date.today()
    used_names: set[str] = set()

    # --- People ------------------------------------------------------------
    owner = User(name="Platform Owner", role=Role.OWNER, department="UniShield 360")
    admin = User(name="Campus Administrator", role=Role.ADMIN, department="Administration")
    faculty = []
    for gender in (Gender.FEMALE, Gender.MALE, Gender.FEMALE):
        faculty.append(
            User(
                name=f"Dr. {_name(rng, gender, used_names)}",
                role=Role.FACULTY,
                gender=gender,
                department="Computer Science",
            )
        )
    student_users = []
    for index in range(1, students + 1):
        gender = rng.choice((Gender.MALE, Gender.FEMALE))
        student_users.append(
            User(
                name=_name(rng, gender, used_names),
                role=Role.STUDENT,
                gender=gender,
                student_roll_no=f"DEMO-{index:03d}",
                department="Computer Science",
                semester="5",
                section=rng.choice(("A", "B")),
            )
        )
    security = User(
        name="Campus Security Officer", role=Role.SECURITY, department="Security & Discipline"
    )
    db.add_all([owner, admin, *faculty, security, *student_users])
    db.flush()

    accounts: list[tuple[str, str]] = []
    if demo_accounts:
        # One hash for all demo accounts: hashing is deliberately slow.
        password_hash = hash_password(DEMO_PASSWORD)
        for user, local in (
            (owner, "owner"),
            (admin, "admin"),
            (faculty[0], "faculty"),
            (security, "security"),
            (student_users[0], "student"),
        ):
            user.email = f"{local}@{DEMO_DOMAIN}"
            user.password_hash = password_hash
            accounts.append((user.role.value, user.email))

    # --- Courses: a 16-week semester that is half-way through -------------------
    this_monday = today - timedelta(days=today.weekday())
    start = this_monday - timedelta(weeks=WEEKS_ELAPSED)
    semester_name = f"Fall {start.year}" if start.month >= 7 else f"Spring {start.year}"
    course_specs = [
        (
            Course(
                course_code="CS-301",
                name="Database Systems",
                type=CourseType.COMBINED,
                gender_allocation=GenderAllocation.MIXED,
                total_credit_hours=4,
                theory_credit_hours=3,
                lab_credit_hours=1,
                theory_weekly_hours=3,
                lab_weekly_hours=3,
            ),
            faculty[0],
            [_slot("Monday", time(9), time(10, 30)), _slot("Wednesday", time(9), time(10, 30))],
            [_slot("Thursday", time(14), time(17))],
        ),
        (
            Course(
                course_code="CS-305",
                name="Artificial Intelligence",
                type=CourseType.THEORY,
                gender_allocation=GenderAllocation.MIXED,
                total_credit_hours=3,
                theory_credit_hours=3,
                lab_credit_hours=0,
                theory_weekly_hours=3,
                lab_weekly_hours=0,
            ),
            faculty[1],
            [_slot("Tuesday", time(11), time(12, 30)), _slot("Thursday", time(11), time(12, 30))],
            [],
        ),
        (
            Course(
                course_code="CS-310",
                name="Computer Vision Lab",
                type=CourseType.LAB,
                gender_allocation=GenderAllocation.MIXED,
                total_credit_hours=1,
                theory_credit_hours=0,
                lab_credit_hours=1,
                theory_weekly_hours=0,
                lab_weekly_hours=3,
            ),
            faculty[2],
            [],
            [_slot("Friday", time(9), time(12))],
        ),
    ]

    all_sessions: list[ClassSession] = []
    enrollments: list[Enrollment] = []
    for course, instructor, theory_slots, lab_slots in course_specs:
        course.semester_weeks = SEMESTER_WEEKS
        course.semester_name = semester_name
        course.start_date = start
        course.instructor = instructor.name
        course.theory_schedule = [s.model_dump(mode="json") for s in theory_slots]
        course.lab_schedule = [s.model_dump(mode="json") for s in lab_slots]
        db.add(course)
        db.flush()

        sessions = timetable.build_sessions(course, theory_slots, lab_slots)
        for session in sessions:
            session.instructor_id = instructor.id
        db.add_all(sessions)
        all_sessions.extend(sessions)

        for student in student_users:
            if course.type is CourseType.COMBINED:
                kind = rng.choices(
                    (EnrollmentType.BOTH, EnrollmentType.THEORY, EnrollmentType.LAB),
                    weights=(8, 1, 1),
                )[0]
            elif course.course_code == "CS-310" and rng.random() < 0.25:
                continue  # an elective lab: not everyone takes it
            else:
                kind = EnrollmentType.BOTH
            enrollments.append(
                Enrollment(student_id=student.id, course_id=course.id, enrollment_type=kind)
            )
    db.add_all(enrollments)
    db.flush()

    # --- Attendance: sessions before today are marked and completed ----------------
    propensity = {student.id: _attendance_propensity(rng) for student in student_users}
    records: list[AttendanceRecord] = []
    marked = 0
    for course, *_ in course_specs:
        course_sessions = [s for s in all_sessions if s.course_id == course.id]
        course_enrollments = [e for e in enrollments if e.course_id == course.id]
        for record in timetable.build_attendance_records(course_sessions, course_enrollments):
            records.append(record)
    sessions_by_id = {s.id: s for s in all_sessions}
    for record in records:
        session = sessions_by_id[record.session_id]
        if session.date >= today:
            continue
        roll = rng.random()
        if roll < propensity[record.student_id]:
            record.status = AttendanceStatus.PRESENT
        elif rng.random() < 0.15:
            record.status = AttendanceStatus.LEAVE
        else:
            record.status = AttendanceStatus.ABSENT
            record.absences_count = 1.0
        marked += 1
    for session in all_sessions:
        if session.date < today:
            session.status = SessionStatus.COMPLETED
    db.add_all(records)
    db.commit()

    return SeedSummary(
        users=3 + len(faculty) + len(student_users),  # owner, admin, security
        courses=len(course_specs),
        enrollments=len(enrollments),
        sessions=len(all_sessions),
        attendance_records=len(records),
        marked_records=marked,
        accounts=tuple(accounts),
    )
