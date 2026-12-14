# Architecture

This document describes the system **as it is today** and the **target architecture** the rebuild is moving towards. It is updated as modules land.

## Current architecture (v0.1.0)

```mermaid
flowchart TB
    CAM[Webcam 0] --> VP

    subgraph API["FastAPI process (backend/main.py)"]
        VP["VideoPipeline thread<br/>cv_pipeline/main_pipeline.py"]
        DET["PersonDetector<br/>YOLOv8n ONNX via OpenCV DNN"]
        TRK["CentroidTracker<br/>greedy centroid matching"]
        PROX["GenderProximityAnalyzer<br/>pairwise pixel distance"]
        REST["REST routes<br/>main.py + routers/attendance_router.py"]
        MJPEG["/api/v1/video_feed (MJPEG)"]
        VP --> DET --> TRK --> PROX
    end

    VP -->|violation rows| DB[(SQLite unishield.db)]
    VP -->|JPEG evidence| FS[[backend/static/violations]]
    VP -->|annotated frames| MJPEG
    REST <--> DB

    subgraph WEB["Next.js frontend"]
        P1[Dashboard — static]
        P2[Live cameras — MJPEG img]
        P3[Violations — polls every 5 s]
        P4[Attendance — full CRUD]
    end

    P2 --> MJPEG
    P3 --> REST
    P4 --> REST
```

### Components

| Component | Location | Responsibility |
| --- | --- | --- |
| API application | `backend/main.py` | Creates tables, mounts static files, core routes, live stream, WebSocket stub, starts the CV thread |
| Attendance API | `backend/routers/attendance_router.py` | Courses, timetable generation, enrollment, sessions, marking, eligibility summary |
| ORM models | `backend/models.py` | `User`, `Course`, `Enrollment`, `ClassSession`, `AttendanceRecord`, `Violation` |
| Detector | `backend/cv_pipeline/detectors/person_detector.py` | ONNX inference, confidence filtering (0.4), NMS, box post-processing |
| Tracker | `backend/cv_pipeline/trackers/byte_tracker.py` | Greedy centroid association (not ByteTrack despite the file name) |
| Proximity rule | `backend/cv_pipeline/classifiers/gender_proximity.py` | Flags male/female pairs whose box centres are under 150 px apart |
| Frontend | `frontend/src/app/` | Dashboard, live cameras, violations review, attendance management |
| Model weights | `ml/weights/` | Downloaded from GitHub Releases by `scripts/download_weights.py` |

### Known structural limitations

- The CV pipeline and the attendance system share no data. Violations are not linked to students.
- There is no authentication or authorisation layer.
- The video pipeline runs inside the API process and opens the camera when the module is imported.
- The WebSocket endpoint is an echo placeholder. The frontend polls instead.

The full list is in [`project-audit.md`](project-audit.md).

## Target architecture (v1.0.0)

```mermaid
flowchart LR
    subgraph Cameras
        C1[IP cameras / RTSP]
        C2[Webcams]
    end

    subgraph Worker["Video worker(s)"]
        ING[Ingestion & reconnect]
        INF[ONNX Runtime detector]
        BT[ByteTrack]
        POL[Policy engines<br/>uniform · proximity]
        FR[Face recognition<br/>attendance]
        ING --> INF --> BT --> POL
        BT --> FR
    end

    subgraph Core["API service · FastAPI"]
        AUTH[Auth & RBAC]
        ACAD[Academic & attendance]
        ELIG[Eligibility engine]
        EVT[Events & review]
        WS[WebSocket gateway]
    end

    C1 & C2 --> ING
    POL -->|events| REDIS[(Redis pub/sub)]
    FR -->|attendance candidates| REDIS
    REDIS --> EVT
    REDIS --> WS
    Core <--> PG[(PostgreSQL)]
    POL --> OBJ[[Evidence storage]]
    WEB[Next.js web app] <-->|REST + WebSocket| Core
```

Design principles for the target system:

1. **Separation of concerns.** Video processing runs in dedicated workers and can scale independently of the API.
2. **Single source of truth for classes and policies.** Training, inference and the UI read the same class registry and policy configuration.
3. **Human in the loop.** Model outputs create *events* and *candidates*; people make the decisions.
4. **Privacy by design.** Consent records, encrypted biometric templates, retention policies and audit logs are built into the data model.
5. **Reproducibility.** Every deployed model is traceable to a dataset version, training configuration and evaluation report.
