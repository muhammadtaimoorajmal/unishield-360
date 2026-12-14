# UniShield 360 — Backend

The FastAPI service behind UniShield 360. It provides the REST API for attendance and violations, runs the computer-vision pipeline in a background thread and serves the live MJPEG stream.

## Layout

```text
backend/
├── app/
│   ├── main.py              Application factory (create_app) and lifespan
│   ├── core/                Settings, logging, request-ID middleware, error handlers
│   ├── db/                  Declarative base, engine/session factory, get_db dependency
│   ├── models/              SQLAlchemy ORM models and enums
│   ├── schemas/             Pydantic request/response models
│   ├── services/            Business logic (timetable generation, eligibility)
│   ├── cv/                  Detector, class interpretation, tracker, proximity rule, video pipeline
│   └── api/
│       ├── router.py        Aggregates all routers
│       └── routes/          health, users, violations, attendance, stream
├── tests/                   pytest suite (runs with the camera disabled)
├── pyproject.toml           Package metadata, dependencies, pytest/ruff/coverage config
└── .env.example             Every configuration variable with its default
```

## Setup

Requires **Python 3.12+**.

```bash
# from the repository root, once — downloads and verifies the model weights
python scripts/download_weights.py

cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
copy .env.example .env            # optional  (macOS/Linux: cp .env.example .env)
```

## Running

```bash
uvicorn app.main:app --reload
```

All paths are resolved from the package location, so the server can be started from any working directory (use `--app-dir backend` when starting from the repository root).

- API: <http://127.0.0.1:8000>
- Interactive docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health/live> and <http://127.0.0.1:8000/health/ready>

The camera is opened in a background thread **after** the server has started, never at import time. If the camera is unavailable the API keeps working, readiness reports `degraded`, and the pipeline retries every `UNISHIELD_CAMERA_RECONNECT_SECONDS`. To run without a camera, set `UNISHIELD_CAMERA_ENABLED=false`.

## Configuration

Settings are read from environment variables prefixed `UNISHIELD_`, or from `backend/.env`. See [`.env.example`](.env.example) for the full list.

| Variable | Default | Purpose |
| --- | --- | --- |
| `UNISHIELD_ENVIRONMENT` | `development` | `development`, `test` or `production` |
| `UNISHIELD_LOG_LEVEL` | `INFO` | Root log level |
| `UNISHIELD_LOG_JSON` | `false` | Emit one JSON object per log line |
| `UNISHIELD_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed browser origins |
| `UNISHIELD_DATABASE_URL` | `sqlite:///backend/unishield.db` (absolute) | SQLAlchemy database URL |
| `UNISHIELD_MEDIA_DIR` | `backend/static` | Evidence snapshots, served at `/static` |
| `UNISHIELD_MODEL_PATH` | `ml/weights/unishield-yolov8n.onnx` | Detector model |
| `UNISHIELD_CAMERA_ENABLED` | `true` | Start the video pipeline on startup |
| `UNISHIELD_CAMERA_SOURCE` | `0` | Webcam index, stream URL or video file |
| `UNISHIELD_DETECTION_CONFIDENCE` | `0.4` | Minimum detection score |
| `UNISHIELD_PROXIMITY_THRESHOLD_PX` | `150` | Proximity rule distance, in pixels |
| `UNISHIELD_VIOLATION_COOLDOWN_SECONDS` | `60` | Minimum gap between repeated events for the same track |

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Service name, version, environment |
| GET | `/health/live` | Liveness probe (process is up) |
| GET | `/health/ready` | Readiness: database, model and camera status (503 only if the database is down) |
| GET, POST | `/api/v1/users` | List / create users |
| GET | `/api/v1/violations` | List violations, newest first (`skip`, `limit`) |
| POST | `/api/v1/violations/{id}/review?status=` | Set status: `pending`, `confirmed` or `dismissed` |
| — | `/api/v1/attendance_module/...` | Courses, enrollment, sessions, marking, eligibility summaries |
| GET | `/api/v1/attendance/{student_id}` | A student's attendance records |
| GET | `/api/v1/video_feed` | Live annotated MJPEG stream (503 if the pipeline is not running) |
| WS | `/ws/live-alerts` | Placeholder echo socket; real alerts arrive in Module 21 |

### Errors

Every error response has the same shape, and every response carries an `X-Request-ID` header (an incoming one is reused when it is safe):

```json
{ "detail": "Course not found", "code": "not_found", "request_id": "3f2c…" }
```

| Status | `code` | When |
| --- | --- | --- |
| 4xx / 503 | status phrase, e.g. `not_found`, `service_unavailable` | Explicit HTTP errors |
| 409 | `conflict` | Unique or foreign-key constraint violated (e.g. duplicate course code) |
| 422 | `validation_error` | Request body, path or query failed validation; `detail` lists the errors |
| 500 | `internal_error` | Unhandled exception (logged with the request ID) |

## Quality checks

```bash
pytest                    # full suite; the camera is never opened
pytest --cov              # with coverage
ruff check .              # lint
ruff format --check .     # formatting
```

Tests that need the real model weights use the `requires_model` marker and are skipped automatically when the weights have not been downloaded.

## Known limitations

These are tracked in the [project audit](../docs/project-audit.md) and fixed in later modules:

- No authentication yet (Module 4). Do not expose the API on a network.
- Tables are created with `create_all`; Alembic migrations arrive in Module 3.
- The detector's garment classes (`Civilian`, `Formal`, `Org Shirt`, `Uniform`) are detected but do not drive policy until the class taxonomy is settled in Module 14.
- Editing a course regenerates its sessions and discards marked attendance (Module 8).
