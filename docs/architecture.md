# Architecture

This document describes the system **as it is today** and the **target architecture** the rebuild is moving towards. It is updated as modules land.

## Current architecture (v0.15.0)

```mermaid
flowchart TB
    CAM["Cameras<br/>webcams · RTSP/HTTP streams · video files"] --> CAPT

    subgraph API["FastAPI process (backend/app)"]
        MW["Middleware<br/>CORS · request ID · access log · 500 handler · security headers"]
        AUTH["Auth & RBAC<br/>app/api/deps.py · JWT + refresh rotation · owner > admin"]
        MEDIA["/api/v1/media (admin, security)"]
        CM["CameraManager<br/>app/cv/manager.py · one pipeline per enabled camera,<br/>shared detector and recogniser"]
        CAPT["Capture thread (per camera)<br/>newest frame only, stale frames skipped"]
        VP["Processing thread<br/>app/cv/pipeline.py"]
        REC["Evidence writer thread"]
        DET["YoloxPersonDetector<br/>app/cv/person_detector.py<br/>(or the custom policy-class detector)"]
        ENG["Inference engine<br/>app/cv/inference.py<br/>OpenVINO GPU/NPU · ONNX Runtime · OpenCV"]
        TRK["ByteTracker<br/>app/cv/tracker.py"]
        ZON["ZoneMap<br/>app/cv/zones.py · watch and ignore areas per camera"]
        RW["Recognition worker thread<br/>app/cv/recognition.py · SigLIP"]
        EVB["EvidenceBook<br/>app/cv/evidence.py · last 8 looks per person"]
        PROX["GenderMixingAnalyzer<br/>app/cv/proximity.py · metres (calibrated per camera),<br/>minimum duration, walking together"]
        REST["REST routes<br/>app/api/routes/*"]
        SVC["Services<br/>auth · access rules · audit trail · timetable · eligibility"]
        HEALTH["/health/live · /health/ready"]
        MJPEG["/api/v1/cameras/{id}/stream (MJPEG)<br/>/api/v1/cameras/{id}/status · /snapshot"]
        CM --> CAPT
        REST -->|add · edit · remove · rules and zones live| CM
        CAPT --> VP --> DET --> TRK --> ZON --> PROX
        ZON --> RW --> EVB --> PROX
        DET --> ENG
        RW --> ENG
        VP --> REC
        REST --> SVC
        AUTH --> REST
        AUTH --> MEDIA
        AUTH --> MJPEG
    end

    REC -->|violation rows with facts| DB[(SQLite by default<br/>Alembic-managed schema)]
    REC -->|snapshot, close-ups and clip| FS[[UNISHIELD_MEDIA_DIR/violations]]
    JAN[Retention clean-up thread] -->|deletes expired evidence| FS
    JAN -->|marks evidence_deleted_at| DB
    MEDIA --> FS
    VP -->|latest JPEG frame| MJPEG
    REST <--> DB
    HEALTH -.->|status| VP
    HEALTH -.->|SELECT 1| DB

    subgraph WEB["Next.js frontend"]
        P0[Sign-in · session gate · role-aware navigation · English / Urdu]
        P1[Dashboard — event summary, latest events, health]
        P2[Live monitoring — camera list, editor with rules and calibration, zone drawing, MJPEG with reconnect]
        P3[Review queue — filters, evidence with close-ups of both people, translated event text]
        P4[Attendance — courses, registers, eligibility]
        P5[Students · Users & access · My account]
    end

    P0 -->|cookies + CSRF + Accept-Language| AUTH
    P1 --> REST
    P1 --> HEALTH
    P2 --> MJPEG
    P3 --> REST
    P3 --> MEDIA
    P4 --> REST
    P5 --> REST
```

### Backend package layout

| Package | Responsibility |
| --- | --- |
| `app/main.py` | `create_app(settings)` application factory. The lifespan applies pending migrations (backing up an existing SQLite file first), ensures the media folder exists, creates the camera manager with the stored detection rules (created from the settings on first start), registers the configured camera on a fresh install and opens every enabled camera (when `UNISHIELD_CAMERA_ENABLED`), and stops them and disposes the engine on shutdown. Engine, session factory, settings and the camera manager live on `app.state`, so tests can build isolated apps |
| `app/core/` | `config.py` typed settings (`UNISHIELD_*` variables, `backend/.env`); `logging.py` text or JSON logs with request IDs; `middleware.py` request-ID, access-log and security-header middleware (unhandled exceptions become 500 responses); `errors.py` uniform error body `{detail, code, request_id}`; `security.py` Argon2id hashing, password policy and the JWT token service; `ratelimit.py` the sign-in failure limiter; `i18n.py` Urdu translations of error and validation messages, chosen by `Accept-Language` |
| `app/db/` | Declarative base with a constraint naming convention, `UTCDateTime` and enum column types, engine and session factory (SQLite: foreign keys on, WAL, transactional DDL), `get_db`, the Alembic migrations and runner (`migrate.py`), the synthetic demo seed, and the `python -m app.db` CLI. See [database.md](database.md) |
| `app/models/` | `User`, `RefreshToken`, `AuditEvent`, `Camera`, `SitePolicy` (the detection rules, one row), `Course`, `Enrollment`, `ClassSession`, `AttendanceRecord`, `Violation`, plus `StrEnum` value sets. Enums, uniqueness, ranges and cascades are enforced by the database |
| `app/schemas/` | Pydantic request and response models, grouped by domain |
| `app/services/` | `auth.py` (credential checks, session issue, refresh rotation with reuse detection, revocation, signed-in devices), `access.py` (who may manage which accounts and grant which roles), `audit.py` (the audit trail), `cameras.py` (source kinds, password masking, keys and the first-start camera), `policy.py` (loading and storing the detection rules), `timetable.py` (session generation, enrollment coverage, attendance rows) and `eligibility.py` (percentages and bands) — pure logic, unit-tested without HTTP |
| `app/cv/` | **Cameras:** `manager.py` keeps one running pipeline per enabled camera, starting, restarting or stopping only the camera that changed, with the detector and recogniser loaded once and shared under locks, and applies the site's detection rules to every pipeline live; `policy.py` the detection rules (switches, the uniform in words, named strictness levels, which wording needs the text encoder). **General perception (default):** `catalog.py` the downloadable model files; `person_detector.py` YOLOX pre-processing, grid decoding and NMS for the COCO person class; `tokenizer.py` a dependency-free SigLIP tokeniser; `recognition.py` the uniform policy in words, swappable uniform prompts (a new wording or a preview without switching), the bundled prompt embeddings (`data/prompt_bank.npz`) and the text encoder loaded on first use, the SigLIP image engine (OpenVINO FP16 on Intel GPUs, ONNX Runtime INT8 on CPUs), person crops and the background `RecognitionWorker`; `evidence.py` per-person evidence windows, decisions and scheduling priority; `factory.py` builds the detector, recogniser and pipeline from settings and lists missing model files; `scenarios.py` and `__main__.py` the scenario runner (`python -m app.cv`). **Shared:** `tracker.py` ByteTrack (Kalman filter, two-stage association); `zones.py` watch and ignore areas and the "where a person stands" test; `proximity.py` the camera model (distance in metres from field of view and body height, with a per-camera correction) and the gender-mixing rule with minimum duration and walking-together detection. **Custom detector:** `model_info.py` reads class names and export details from the ONNX file's metadata; `taxonomy.py` maps class names to the three policy roles (`male_compliant`, `male_violation`, `female`) and ignores every other class; `inference.py` the inference engines (ONNX Runtime, OpenVINO, OpenCV), automatic choice of the fastest and fallback when a configured one cannot start; `detector.py` training-identical letterbox, a warm-up run that checks the model's output at start-up, vectorised decoding restricted to policy classes, and NMS, with per-stage timings; `pipeline.py` the capture, processing and evidence threads, aspect-preserving resizing, overlays with each person's status, event recording, MJPEG frame sharing and live performance figures. The ML tooling in `ml/` (evaluation, datasets, training) reuses this detector, see [model-evaluation.md](model-evaluation.md) |
| `app/api/` | `deps.py` authentication (bearer or cookie + CSRF) and `require_roles`. Routes: `health`, `auth`, `users` (and the `/api/v1/audit` access log), `media`, `violations`, `attendance` (and the legacy `/api/v1/attendance/{id}` route), `cameras` (the camera registry, each camera's stream and live status), `policy` (the detection rules and the uniform preview), `stream` (the default camera's stream and the WebSocket placeholder) |

### Request lifecycle

1. CORS middleware (outermost) answers pre-flight requests for configured origins.
2. `RequestContextMiddleware` assigns a request ID, stores it in a context variable for logging, and adds the `X-Request-ID` response header.
3. The route's dependencies authenticate the caller (bearer token, or cookie plus CSRF header for writes) and check its role; failures return 401 or 403.
4. The route runs with a database session from `get_db`, which is closed afterwards.
5. Expected errors (HTTP, validation, integrity) are rendered by the exception handlers; anything else is logged with a traceback and returned as a 500 with the same body shape.
6. One access-log line is written with method, path, status and duration.

### Video pipeline lifecycle

- Each enabled camera has its own pipeline, managed by `CameraManager`. Adding, editing or switching off a camera through the API starts, restarts or stops only that camera; a camera that fails to start never keeps the others off.
- The camera is opened **inside the capture thread** after the server has started. If it cannot be opened, or 30 consecutive reads fail, the thread waits `UNISHIELD_CAMERA_RECONNECT_SECONDS` and tries again; the API stays available throughout. Live cameras are asked for a one-frame driver buffer and, for local webcams, the processing resolution.
- The capture thread keeps only the newest frame. The processing thread always takes the newest one; a frame replaced before it was taken is counted as skipped. The video on screen is therefore at most one processing step behind the camera, whatever the camera's speed. A video file used as a source plays at its own frame rate and loops.
- Events are handed to a single evidence-writer thread, so writing a snapshot, a clip and a database row never pauses the video. Stopping the pipeline hands over the clips collected so far and waits for everything already raised.
- The pipeline measures the published and captured frame rates, detection time and the delay from camera to published frame, served at `GET /api/v1/cameras/{id}/status` and summarised across cameras in `/health/ready` ("2 of 3 cameras live").
- Each processed frame is JPEG-encoded once and published through a condition variable. Every MJPEG viewer waits for the next new frame instead of polling.
- Person recognition never blocks the processing thread. Each frame, up to `UNISHIELD_RECOGNITIONS_PER_FRAME` people are queued for the recognition worker, most urgent first (new, then undecided, then due for a re-check); the queue holds at most four jobs and one per person, so it can never fall behind. Crops are cut from the full-resolution frame.
- A camera's rules, mixing distance, distance correction, field of view and zones are applied to its running pipeline (`VideoPipeline.configure`) without a restart; each frame uses one consistent set.
- The site's detection rules (`CameraManager.set_policy`) reach every running pipeline the same way. A new uniform wording is encoded before it is saved, swapped into the shared recogniser in one assignment, and makes each pipeline discard the uniform looks taken before it (on its next frame, so the processing thread is the only writer of evidence); a look still in the recognition queue from before counts for gender only. Previews (`VideoPipeline.preview`) judge the newest analysed frame with an unsaved wording through the same recogniser lock, without touching the live evidence.
- Overlays are always drawn on a copy of the camera frame, so close-ups, previews and zone snapshots never contain labels, whatever the camera's resolution. People outside the camera's zones are tracked and drawn but never recognised or checked.
- Clips cost no extra encoding: the JPEG each frame is published as also goes into a rolling buffer (10 frames per second, the last 3 seconds), from which a new event's clip is collected and then written as WebM by the evidence writer (`app/cv/clips.py`).
- Each pipeline keeps an incident book (`app/cv/incidents.py`) that the processing thread updates with the tracks in view every frame. An event about the same people as a recent one (same track, or a person who vanished up to 20 seconds ago and looks the same) is marked as a repeat; the evidence writer, the only thread that knows the stored event ids, adds it to the earlier event's `occurrences`, or records it as a new event if the earlier one has been reviewed.
- An `EvidenceJanitor` thread started with the application deletes evidence the retention policy no longer allows, shortly after start-up and then periodically, and at once when an administrator shortens the retention.
- Events are rate-limited per track and type by `UNISHIELD_VIOLATION_COOLDOWN_SECONDS`. Snapshots are written after all overlays are drawn, with collision-free file names; next to each snapshot the evidence writer saves a close-up of every person involved, cut from the full-resolution frame, and the event row stores its facts (rule, distance, duration, walking together, track numbers and close-ups) for translated descriptions.
- `GET /health/ready` reports the database (including its schema revision), model and camera states; it returns 503 only when the database is unreachable or not migrated.

### Deployment

The backend and the web app are shipped as container images and run behind a Caddy reverse proxy that serves both on one origin, with PostgreSQL as the database. See [deployment.md](deployment.md) for the topology, configuration and operations.

### Build and quality pipeline

| Workflow | Runs on | What it does |
| --- | --- | --- |
| `ci.yml` | every push and pull request | Backend: Ruff, `alembic check`, the test suite on Python 3.13 with locked dependencies (SQLite and PostgreSQL 17) and on Python 3.12 with the newest allowed dependencies; frontend: type-check, lint (zero warnings), production build; Compose file validation |
| `docker.yml` | `main`, version tags, pull requests touching the images | Builds both images natively on amd64 and arm64 runners and merges them into multi-architecture images: `edge` from `main`, `X.Y.Z`, `X.Y` and `latest` from tags, with SBOM and build-provenance attestations |
| `codeql.yml` | every push and pull request, weekly | Security analysis of the Python, TypeScript and workflow code |
| Dependabot | weekly | Grouped updates for pip, npm, GitHub Actions, Docker base images and Compose images |

### Known structural limitations

- The CV pipeline and the attendance system share no data. Violations are not linked to students.
- The camera pipelines run inside the API process as threads. One machine serves several cameras; very large installations would need separate video worker processes.
- The WebSocket endpoint is an echo placeholder. The frontend polls instead (Module 16).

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
        INF[Person detector<br/>YOLOX]
        BT[ByteTrack]
        REC[Recognition<br/>SigLIP · gender · uniform]
        POL[Policy engines<br/>uniform · gender mixing]
        FR[Face recognition<br/>attendance]
        ING --> INF --> BT --> POL
        BT --> REC --> POL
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
