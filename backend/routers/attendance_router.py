from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime, date

import models, schemas, database

router = APIRouter(prefix="/api/v1/attendance_module", tags=["Attendance Module"])

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- COURSES ---
@router.get("/courses", response_model=List[schemas.Course])
def get_courses(db: Session = Depends(get_db)):
    return db.query(models.Course).all()

from datetime import timedelta

@router.post("/courses", response_model=schemas.Course)
def create_course(course: schemas.CourseCreate, db: Session = Depends(get_db)):
    course_data = course.model_dump()
    course_data["theory_schedule"] = [item.model_dump(mode="json") for item in course.theory_schedule]
    course_data["lab_schedule"] = [item.model_dump(mode="json") for item in course.lab_schedule]
    
    db_course = models.Course(**course_data)
    db.add(db_course)
    db.commit()
    db.refresh(db_course)
    
    # Auto-generate 16-week schedule
    if db_course.start_date:
        current_date = db_course.start_date
        week_start = current_date - timedelta(days=current_date.weekday())
        
        day_map = {
            "Monday": 0, "Tuesday": 1, "Wednesday": 2, 
            "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6
        }
        
        for week in range(db_course.semester_weeks):
            # Theory sessions
            for t_item in course.theory_schedule:
                offset_days = day_map.get(t_item.day_of_week, 0)
                session_date = week_start + timedelta(weeks=week, days=offset_days)
                
                if session_date < current_date:
                    continue
                    
                t_session = models.ClassSession(
                    course_id=db_course.id,
                    instructor_id=1,
                    session_type="theory",
                    status="pending",
                    date=session_date,
                    start_time=t_item.start_time,
                    end_time=t_item.end_time,
                )
                db.add(t_session)
                
            # Lab sessions
            for l_item in course.lab_schedule:
                offset_days = day_map.get(l_item.day_of_week, 0)
                session_date = week_start + timedelta(weeks=week, days=offset_days)
                
                if session_date < current_date:
                    continue
                    
                l_session = models.ClassSession(
                    course_id=db_course.id,
                    instructor_id=1,
                    session_type="lab",
                    status="pending",
                    date=session_date,
                    start_time=l_item.start_time,
                    end_time=l_item.end_time,
                )
                db.add(l_session)
        db.commit()

    return db_course

@router.delete("/courses/{course_id}", response_model=dict)
def delete_course(course_id: int, db: Session = Depends(get_db)):
    course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    
    # Delete related enrollments, sessions, and attendance records
    db.query(models.Enrollment).filter(models.Enrollment.course_id == course_id).delete()
    
    sessions = db.query(models.ClassSession).filter(models.ClassSession.course_id == course_id).all()
    session_ids = [s.id for s in sessions]
    
    if session_ids:
        db.query(models.AttendanceRecord).filter(models.AttendanceRecord.session_id.in_(session_ids)).delete()
        db.query(models.ClassSession).filter(models.ClassSession.course_id == course_id).delete()
        
    db.delete(course)
    db.commit()
    return {"message": "Course deleted successfully"}

@router.put("/courses/{course_id}", response_model=schemas.Course)
def update_course(course_id: int, course_update: schemas.CourseCreate, db: Session = Depends(get_db)):
    db_course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not db_course:
        raise HTTPException(status_code=404, detail="Course not found")
        
    update_data = course_update.model_dump()
    update_data["theory_schedule"] = [item.model_dump(mode="json") for item in course_update.theory_schedule]
    update_data["lab_schedule"] = [item.model_dump(mode="json") for item in course_update.lab_schedule]
        
    for key, value in update_data.items():
        setattr(db_course, key, value)
        
    db.commit()
    db.refresh(db_course)
    
    # Auto-regenerate 16-week schedule based on new update (Full Wipe & Sync)
    sessions = db.query(models.ClassSession).filter(models.ClassSession.course_id == db_course.id).all()
    session_ids = [s.id for s in sessions]
    
    if session_ids:
        # Delete all attendance records and sessions to start fresh
        db.query(models.AttendanceRecord).filter(models.AttendanceRecord.session_id.in_(session_ids)).delete(synchronize_session=False)
        db.query(models.ClassSession).filter(models.ClassSession.course_id == db_course.id).delete(synchronize_session=False)
        db.commit()
    
    if db_course.start_date:
        current_date = db_course.start_date
        week_start = current_date - timedelta(days=current_date.weekday())
        
        day_map = {
            "Monday": 0, "Tuesday": 1, "Wednesday": 2, 
            "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6
        }
        
        new_sessions = []
        for week in range(db_course.semester_weeks):
            # Theory sessions
            for t_item in course_update.theory_schedule:
                offset_days = day_map.get(t_item.day_of_week, 0)
                session_date = week_start + timedelta(weeks=week, days=offset_days)
                if session_date < current_date: continue
                    
                t_session = models.ClassSession(
                    course_id=db_course.id,
                    instructor_id=1,
                    session_type="theory",
                    status="pending",
                    date=session_date,
                    start_time=t_item.start_time,
                    end_time=t_item.end_time,
                )
                db.add(t_session)
                new_sessions.append(t_session)
                
            # Lab sessions
            for l_item in course_update.lab_schedule:
                offset_days = day_map.get(l_item.day_of_week, 0)
                session_date = week_start + timedelta(weeks=week, days=offset_days)
                if session_date < current_date: continue
                    
                l_session = models.ClassSession(
                    course_id=db_course.id,
                    instructor_id=1,
                    session_type="lab",
                    status="pending",
                    date=session_date,
                    start_time=l_item.start_time,
                    end_time=l_item.end_time,
                )
                db.add(l_session)
                new_sessions.append(l_session)
                
        db.flush() # Flush to get session IDs
        
        # Re-generate attendance records for enrolled students
        enrollments = db.query(models.Enrollment).filter(models.Enrollment.course_id == db_course.id).all()
        
        for session in new_sessions:
            for e in enrollments:
                if e.enrollment_type == "both" or e.enrollment_type == session.session_type:
                    att = models.AttendanceRecord(
                        session_id=session.id,
                        student_id=e.student_id,
                        status=models.AttendanceStatus.UNMARKED,
                        absences_count=0.0
                    )
                    db.add(att)
                
        db.commit()
        
    return db_course

# --- USERS / STUDENTS ---
@router.get("/users", response_model=List[schemas.User])
def get_users(role: str = None, db: Session = Depends(get_db)):
    query = db.query(models.User)
    if role:
        query = query.filter(models.User.role == role)
    return query.all()

# --- ENROLLMENTS ---
@router.post("/enrollments", response_model=schemas.Enrollment)
def enroll_student(enrollment: schemas.EnrollmentCreate, db: Session = Depends(get_db)):
    existing = db.query(models.Enrollment).filter_by(student_id=enrollment.student_id, course_id=enrollment.course_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Student already enrolled in this course")
    
    # Verify student exists or create them if we are manually adding via UI
    student = db.query(models.User).filter_by(id=enrollment.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
        
    db_enrollment = models.Enrollment(**enrollment.model_dump())
    db.add(db_enrollment)
    db.commit()
    db.refresh(db_enrollment)
    
    # Auto-generate UNMARKED attendance records for all existing sessions of this course
    course_sessions = db.query(models.ClassSession).filter_by(course_id=enrollment.course_id).all()
    for session in course_sessions:
        if db_enrollment.enrollment_type == "both" or db_enrollment.enrollment_type == session.session_type:
            att = models.AttendanceRecord(
                session_id=session.id,
                student_id=enrollment.student_id,
                status=models.AttendanceStatus.UNMARKED,
                absences_count=0.0
            )
            db.add(att)
    db.commit()
    
    return db_enrollment

@router.post("/enrollments/auto")
def auto_enroll_student(payload: dict, db: Session = Depends(get_db)):
    course_id = payload.get("course_id")
    student_name = payload.get("student_name")
    roll_no = payload.get("roll_no")
    enrollment_type = payload.get("enrollment_type", "both")
    
    if not course_id or not student_name or not roll_no:
        raise HTTPException(status_code=400, detail="Missing required fields")
        
    student = db.query(models.User).filter_by(student_roll_no=roll_no).first()
    if not student:
        student = models.User(name=student_name, student_roll_no=roll_no, role=models.RoleEnum.STUDENT)
        db.add(student)
        db.commit()
        db.refresh(student)
        
    existing = db.query(models.Enrollment).filter_by(student_id=student.id, course_id=course_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Student already enrolled")
        
    enrollment = models.Enrollment(student_id=student.id, course_id=course_id, enrollment_type=enrollment_type)
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    
    course_sessions = db.query(models.ClassSession).filter_by(course_id=course_id).all()
    for session in course_sessions:
        if enrollment.enrollment_type == "both" or enrollment.enrollment_type == session.session_type:
            att = models.AttendanceRecord(
                session_id=session.id,
                student_id=student.id,
                status=models.AttendanceStatus.UNMARKED,
                absences_count=0.0
            )
            db.add(att)
    db.commit()
    return {"status": "success"}

@router.get("/courses/{course_id}/students", response_model=List[schemas.User])
def get_enrolled_students(course_id: int, db: Session = Depends(get_db)):
    enrollments = db.query(models.Enrollment).filter(models.Enrollment.course_id == course_id).all()
    students = []
    for e in enrollments:
        student_dict = {c.name: getattr(e.student, c.name) for c in e.student.__table__.columns}
        student_dict["enrollment_type"] = e.enrollment_type
        students.append(student_dict)
    return students

@router.delete("/enrollments/{course_id}/{student_id}")
def remove_student_enrollment(course_id: int, student_id: int, db: Session = Depends(get_db)):
    enrollment = db.query(models.Enrollment).filter_by(course_id=course_id, student_id=student_id).first()
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
        
    # Find all sessions for this course
    course_sessions = db.query(models.ClassSession).filter_by(course_id=course_id).all()
    session_ids = [s.id for s in course_sessions]
    
    # Delete all attendance records for this student in these sessions
    if session_ids:
        db.query(models.AttendanceRecord).filter(
            models.AttendanceRecord.student_id == student_id,
            models.AttendanceRecord.session_id.in_(session_ids)
        ).delete(synchronize_session=False)
        
    # Delete the enrollment
    db.delete(enrollment)
    db.commit()
    
    return {"status": "success", "message": "Student enrollment and associated attendance records removed"}

# --- SESSIONS ---
@router.post("/sessions", response_model=schemas.ClassSession)
def create_session(session: schemas.ClassSessionCreate, db: Session = Depends(get_db)):
    db_session = models.ClassSession(**session.model_dump())
    db.add(db_session)
    db.commit()
    db.refresh(db_session)
    
    # Automatically create UNMARKED attendance records for all enrolled students
    enrollments = db.query(models.Enrollment).filter(models.Enrollment.course_id == session.course_id).all()
    for enrollment in enrollments:
        att = models.AttendanceRecord(
            session_id=db_session.id,
            student_id=enrollment.student_id,
            status=models.AttendanceStatus.UNMARKED,
            absences_count=0.0
        )
        db.add(att)
    db.commit()
    return db_session

@router.get("/courses/{course_id}/sessions", response_model=List[schemas.ClassSession])
def get_course_sessions(course_id: int, db: Session = Depends(get_db)):
    return db.query(models.ClassSession).filter(models.ClassSession.course_id == course_id).order_by(models.ClassSession.date.desc()).all()

# --- ATTENDANCE ---
@router.get("/sessions/{session_id}/attendance", response_model=List[schemas.AttendanceRecord])
def get_session_attendance(session_id: int, db: Session = Depends(get_db)):
    return db.query(models.AttendanceRecord).filter(models.AttendanceRecord.session_id == session_id).all()

@router.put("/attendance/{record_id}")
def mark_attendance(record_id: int, status: str, db: Session = Depends(get_db)):
    record = db.query(models.AttendanceRecord).filter(models.AttendanceRecord.id == record_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Record not found")
    
    record.status = status
    record.absences_count = 1.0 if status == models.AttendanceStatus.ABSENT else 0.0
    db.commit()
    db.refresh(record)
    
    # Check if all records for this session are marked, if so mark session as COMPLETED
    session = record.session
    unmarked = db.query(models.AttendanceRecord).filter(
        models.AttendanceRecord.session_id == session.id,
        models.AttendanceRecord.status == models.AttendanceStatus.UNMARKED
    ).count()
    
    if unmarked == 0 and session.status != models.SessionStatusEnum.COMPLETED:
        session.status = models.SessionStatusEnum.COMPLETED
        db.commit()
        
    return {"status": "success", "record": record}

@router.put("/sessions/{session_id}/status")
def update_session_status(session_id: int, status: str, db: Session = Depends(get_db)):
    if status not in ["pending", "completed"]:
        raise HTTPException(status_code=400, detail="Invalid status")
        
    session = db.query(models.ClassSession).filter(models.ClassSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    session.status = status
    db.commit()
    return {"message": f"Session status updated to {status}"}

# --- SUMMARY & CALCULATIONS ---
@router.get("/students/{student_id}/summary")
def get_student_summary(student_id: int, db: Session = Depends(get_db)):
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
        
    enrollments = db.query(models.Enrollment).filter(models.Enrollment.student_id == student_id).all()
    
    courses_summary = []
    
    for e in enrollments:
        course = e.course
        
        def append_summary(c_name, c_code, s_type_filter):
            query = db.query(models.ClassSession).filter(
                models.ClassSession.course_id == course.id,
                models.ClassSession.status == models.SessionStatusEnum.COMPLETED
            )
            if s_type_filter:
                query = query.filter(models.ClassSession.session_type == s_type_filter)
                
            completed_sessions = query.all()
            total_conducted = len(completed_sessions)
            
            absences = 0.0
            if total_conducted > 0:
                session_ids = [s.id for s in completed_sessions]
                records = db.query(models.AttendanceRecord).filter(
                    models.AttendanceRecord.student_id == student_id,
                    models.AttendanceRecord.session_id.in_(session_ids)
                ).all()
                absences = sum([r.absences_count for r in records])
                
            attended = total_conducted - absences
            percentage = (attended / total_conducted * 100) if total_conducted > 0 else 100.0
            
            eligibility = "Eligible"
            if percentage < 65:
                eligibility = "Not Eligible"
            elif percentage < 75:
                eligibility = "At Risk"
                
            pending_query = db.query(models.ClassSession).filter(
                models.ClassSession.course_id == course.id,
                models.ClassSession.status == models.SessionStatusEnum.PENDING
            )
            if s_type_filter:
                pending_query = pending_query.filter(models.ClassSession.session_type == s_type_filter)
            pending_sessions = pending_query.count()
            
            courses_summary.append({
                "course": c_name,
                "course_code": c_code,
                "instructor": course.instructor if course.instructor else "TBD",
                "total_conducted": total_conducted,
                "attended": attended,
                "absent": absences,
                "percentage": percentage,
                "eligibility": eligibility,
                "pending_sessions": pending_sessions
            })

        if course.type == 'combined':
            if e.enrollment_type in ['both', 'theory']:
                append_summary(f"{course.name} (Theory)", f"{course.course_code}-T", "theory")
            if e.enrollment_type in ['both', 'lab']:
                append_summary(f"{course.name} (Lab)", f"{course.course_code}-L", "lab")
        else:
            append_summary(course.name, course.course_code, None)
        
    return {
        "student": {
            "id": student.id,
            "name": student.name,
            "roll_no": student.student_roll_no
        },
        "courses": courses_summary
    }
