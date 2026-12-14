# Architecture

This document describes the system **as it is today** and the **target architecture** the rebuild is moving towards. It is updated as modules land.

## Current architecture (v0.3.0)

```mermaid
flowchart TB
    CAM["Camera source<br/>webcam index · stream URL · video file"] --> VP

    subgraph API["FastAPI process (backend/app)"]
        MW["Middleware<br/>CORS · request ID · access log · 500 handler"]
        VP["VideoPipeline thread<br/>app/cv/pipeline.py"]
        DET["PersonDetector<br/>YOLOv8n ONNX via OpenCV DNN"]
        CLS["Class interpretation<br/>app/cv/classes.py"]
        TRK["CentroidTracker"]
        PROX["GenderProximityAnalyzer<br/>pairwise pixel distance"]
        REST["REST routes<br/>app/api/routes/*"]
        SVC["Services<br/>timetable · eligibility"]
        HEALTH["/health/live · /health/ready"]
        MJPEG["/api/v1/video_feed (MJPEG)"]
        VP --> DET --> CLS --> TRK --> PROX
        REST --> SVC
    end

    VP -->|violation rows| DB[(SQLite by default<br/>Alembic-managed schema)]
    VP -->|JPEG evidence| FS[[UNISHIELD_MEDIA_DIR/violations]]
    VP -->|latest JPEG frame| MJPEG
    REST <--> DB
    HEALTH -.->|status| VP
    HEALTH -.->|SELECT 1| DB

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

### Backend package layout

| Package | Responsibility |
| --- | --- |
| `app/main.py` | `create_app(settings)` application factory. The lifespan applies pending migrations (backing up an existing SQLite file first), ensures the media folder exists, starts the video pipeline (when `UNISHIELD_CAMERA_ENABLED`) and stops it and disposes the engine on shutdown. Engine, session factory, settings and pipeline live on `app.state`, so tests can build isolated apps |
| `app/core/` | `config.py` typed settings (`UNISHIELD_*` variables, `backend/.env`); `logging.py` text or JSON logs with request IDs; `middleware.py` request-ID and access-log middleware that also turns unhandled exceptions into 500 responses; `errors.py` uniform error body `{detail, code, request_id}` |
| `app/db/` | Declarative base with a constraint naming convention, `UTCDateTime` and enum column types, engine and session factory (SQLite: foreign keys on, WAL, transactional DDL), `get_db`, the Alembic migrations and runner (`migrate.py`), the synthetic demo seed, and the `python -m app.db` CLI. See [database.md](database.md) |
| `app/models/` | `User`, `Course`, `Enrollment`, `ClassSession`, `AttendanceRecord`, `Violation`, plus `StrEnum` value sets. Enums, uniqueness, ranges and cascades are enforced by the database |
| `app/schemas/` | Pydantic request and response models, grouped by domain |
| `app/services/` | `timetable.py` (session generation, enrollment coverage, attendance rows) and `eligibility.py` (percentages and bands) — pure logic, unit-tested without HTTP |
| `app/cv/` | `detector.py` ONNX inference and NMS; `classes.py` the 7 model classes and how each is interpreted; `tracker.py`; `proximity.py`; `pipeline.py` the capture thread, overlays, event recording and MJPEG frame sharing |
| `app/api/routes/` | `health`, `users`, `violations`, `attendance` (and the legacy `/api/v1/attendance/{id}` route), `stream` (MJPEG and the WebSocket placeholder) |

### Request lifecycle

1. CORS middleware (outermost) answers pre-flight requests for configured origins.
2. `RequestContextMiddleware` assigns a request ID, stores it in a context variable for logging, and adds the `X-Request-ID` response header.
3. The route runs with a database session from `get_db`, which is closed afterwards.
4. Expected errors (HTTP, validation, integrity) are rendered by the exception handlers; anything else is logged with a traceback and returned as a 500 with the same body shape.
5. One access-log line is written with method, path, status and duration.

### Video pipeline lifecycle

- The camera is opened **inside the worker thread** after the server has started. If it cannot be opened, or 30 consecutive reads fail, the thread waits `UNISHIELD_CAMERA_RECONNECT_SECONDS` and tries again; the API stays available throughout.
- Each processed frame is JPEG-encoded once and published through a condition variable. Every MJPEG viewer waits for the next new frame instead of polling.
- Events are rate-limited per track and type by `UNISHIELD_VIOLATION_COOLDOWN_SECONDS`. Snapshots are written after all overlays are drawn, with collision-free file names.
- `GET /health/ready` reports the database (including its schema revision), model and camera states; it returns 503 only when the database is unreachable or not migrated.

### Known structural limitations

- The CV pipeline and the attendance system share no data. Violations are not linked to students.
- There is no authentication or authorisation layer (Module 4).
- The video pipeline still runs inside the API process, with a single camera (separate workers in Module 17).
- Violation confidence is a fixed placeholder, not the model score (Modules 18–20).
- The WebSocket endpoint is an echo placeholder. The frontend polls instead (Module 21).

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
