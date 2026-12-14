from fastapi import FastAPI, Depends, HTTPException, WebSocket
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List
import uvicorn

import models, schemas, database
from routers import attendance_router

# Create DB tables
models.Base.metadata.create_all(bind=database.engine)

app = FastAPI(title="UniShield 360 API", version="1.0.0")

app.include_router(attendance_router.router)

# Allow CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # For production, restrict this to the frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

import os
# Ensure static directory exists
os.makedirs("static/violations", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

import os
# Ensure static directory exists
os.makedirs("static/violations", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Dependency
def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/")
def read_root():
    return {"message": "Welcome to UniShield 360 API"}

@app.get("/api/v1/users", response_model=List[schemas.User])
def get_users(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return db.query(models.User).offset(skip).limit(limit).all()

@app.post("/api/v1/users", response_model=schemas.User)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = models.User(**user.model_dump())
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user

@app.get("/api/v1/violations", response_model=List[schemas.Violation])
def get_violations(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return db.query(models.Violation).order_by(models.Violation.timestamp.desc()).offset(skip).limit(limit).all()

@app.post("/api/v1/violations/{violation_id}/review", response_model=schemas.Violation)
def review_violation(violation_id: int, status: models.ViolationStatus, db: Session = Depends(get_db)):
    violation = db.query(models.Violation).filter(models.Violation.id == violation_id).first()
    if not violation:
        raise HTTPException(status_code=404, detail="Violation not found")
    violation.status = status
    db.commit()
    db.refresh(violation)
    return violation

@app.get("/api/v1/attendance/{student_id}", response_model=List[schemas.AttendanceRecord])
def get_student_attendance(student_id: int, db: Session = Depends(get_db)):
    records = db.query(models.AttendanceRecord).filter(models.AttendanceRecord.student_id == student_id).all()
    return records

import cv2
import time
from fastapi.responses import StreamingResponse
from cv_pipeline.main_pipeline import VideoPipeline

# Global video pipeline instance
video_pipeline = VideoPipeline(camera_id="webcam", source=0)

@app.on_event("startup")
def startup_event():
    video_pipeline.start()

@app.on_event("shutdown")
def shutdown_event():
    video_pipeline.stop()

def gen_frames():
    while True:
        if video_pipeline.latest_frame is not None:
            ret, buffer = cv2.imencode('.jpg', video_pipeline.latest_frame)
            if ret:
                frame = buffer.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
        else:
            time.sleep(0.1)

@app.get("/api/v1/video_feed")
def video_feed():
    return StreamingResponse(gen_frames(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.websocket("/ws/live-alerts")
async def websocket_alerts(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            # Placeholder for sending live alerts from CV pipeline
            data = await websocket.receive_text()
            await websocket.send_text(f"Message text was: {data}")
    except Exception as e:
        print(f"WebSocket Error: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
