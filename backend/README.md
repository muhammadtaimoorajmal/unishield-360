# UniShield 360 — Backend

The FastAPI service behind UniShield 360. It provides the REST API for attendance and violations, runs the computer-vision pipeline in a background thread and serves the live MJPEG stream.

## Layout

```text
backend/
├── app/
│   ├── main.py              Application factory (create_app) and lifespan
│   ├── core/                Settings, logging, request-ID middleware, error handlers, i18n (Urdu messages)
│   ├── db/                  Engine/session, column types, migrations runner, demo seed, CLI
│   │   └── migrations/      Alembic environment and revisions
│   ├── models/              SQLAlchemy ORM models and enums
│   ├── schemas/             Pydantic request/response models
│   ├── services/            Business logic (timetable generation, eligibility)
│   ├── cv/                  Person detector (YOLOX), recognition (SigLIP), ByteTrack, evidence, gender-mixing rule,
│   │                        custom-model support, inference engines, video pipeline, scenario runner
│   └── api/
│       ├── router.py        Aggregates all routers
│       └── routes/          health, users, violations, attendance, stream
├── tests/                   pytest suite (runs with the camera disabled)
├── alembic.ini              Alembic configuration (for authoring new revisions)
├── pyproject.toml           Package metadata, dependencies, pytest/ruff/coverage config
└── .env.example             Every configuration variable with its default
```

## Setup

Requires **Python 3.12+**.

```bash
# from the repository root, once — downloads and verifies the models (about 250 MB)
python scripts/download_models.py

cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
copy .env.example .env            # optional  (macOS/Linux: cp .env.example .env)
```

## Running

```bash
python -m app.db seed           # optional: synthetic demo data for an empty database
uvicorn app.main:app --reload
```

All paths are resolved from the package location, so the server can be started from any working directory (use `--app-dir backend` when starting from the repository root).

- API: <http://127.0.0.1:8000>
- Interactive docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health/live> and <http://127.0.0.1:8000/health/ready>

Cameras are registered in the database and managed on the monitoring page or through `/api/v1/cameras` (see [Cameras](#cameras)). Each enabled camera has its own pipeline, opened in background threads **after** the server has started, never at import time. If a camera is unavailable the API keeps working, readiness reports it, and its pipeline retries every `UNISHIELD_CAMERA_RECONNECT_SECONDS`. To run without opening any camera, set `UNISHIELD_CAMERA_ENABLED=false`.

### Cameras

A camera is a **webcam** (its index: `0` is the built-in one), a **network stream** (`rtsp://`, `http://` and other stream URLs) or a **video file** on the server, played at its own frame rate in a loop. Each camera has a name, an optional location, a short key used on events and evidence (`main-gate`, made from the name if not given), a horizontal field of view used to measure distances, and mirror and on/off switches.

- **One pipeline per camera.** Every enabled camera gets its own capture, processing and evidence threads, so a slow or broken camera never holds up the others. The detector and recogniser are loaded once and shared, with a lock around each call.
- **Changes apply at once.** Adding, editing or switching a camera on or off starts, restarts or stops only its pipeline; renaming it or changing its location restarts nothing.
- **Passwords stay on the server.** A stream URL's password (and `password`, `token` or `key` query parameters) is returned as `***`. Sending the masked URL back keeps the stored password, so an administrator can change the path or port without retyping it. The audit log records every change with the password masked.
- **First start.** When no camera is registered and `UNISHIELD_CAMERA_ENABLED` is on, the camera described by `UNISHIELD_CAMERA_ID`, `_SOURCE`, `_MIRROR` and `_HFOV_DEG` is registered (the laptop webcam by default), so a new installation works out of the box and an existing one keeps its camera.
- **Live state.** Each camera reports `live`, `connecting`, `offline` (cannot be reached, with the reason), `stopped` or `disabled`, with its frame rate, delay and people in view.
- **Rules and calibration per camera.** `mixing_enabled`, `uniform_enabled`, `mixing_distance_m` (0.5–50, new cameras take `UNISHIELD_MIXING_DISTANCE_M`), `distance_scale` (0.25–4, a correction for estimated distances) and `zones`. These, and the field of view, are applied to the running pipeline without a restart; a rule switched off for the whole site stays off.
- **Zones** (`app/cv/zones.py`). Up to 12 polygons per camera, corners as fractions of the picture: `watch` zones limit the rules to people standing inside them, `ignore` zones exclude people standing inside them. A person stands at the bottom middle of their box. People outside are drawn as "Not watched" and never sent to the recogniser, which also saves time. `GET /api/v1/cameras/{id}/snapshot` returns the picture the zones are drawn on.
- **Evidence.** Each event stores its snapshot, a close-up of every person involved (`<snapshot>_man.jpg`, `<snapshot>_woman.jpg`) and `facts`: the rule, the distance and duration of a mixing event, whether the two were walking together (both moved the same way), and each person's track number and close-up. The web app writes the event sentence from the facts in the reader's language; `details` keeps an English sentence for logs.

### Evidence pipeline

What each event keeps, and for how long (`app/cv/clips.py`, `app/cv/incidents.py`, `app/services/evidence.py`):

- **Clips.** The processing thread hands every annotated frame it has already encoded for the live stream to a rolling buffer (10 frames per second, so recording costs no extra encoding). A new event takes the last `UNISHIELD_CLIP_PRE_SECONDS` (3) and the next `UNISHIELD_CLIP_POST_SECONDS` (4) of video, written by the evidence thread as `<snapshot>.webm` (VP8 at 600 kbit/s, about 0.5 MB, which every current browser plays). At most three clips are collected at once per camera; an event beyond that keeps its snapshot. `clip_url` on the event points to it; `/api/v1/media` serves it with HTTP range support, so the player can seek.
- **Merged repeats.** An event of the same rule about the same people within the merge window (5 minutes by default) is counted on the earlier event (`occurrences`, `last_seen_at`) instead of creating a new one. Two sightings are the same person when they share a track, or when the earlier person's track has left the view no more than 20 seconds ago and the two look alike (SigLIP appearance similarity of 0.96 or more). People in view at the same time are never merged: on local footage, different people side by side reached a similarity of 0.97. A repeat of an event that was already reviewed starts a new event.
- **Retention.** A background clean-up (a minute after start-up, then every `UNISHIELD_EVIDENCE_SWEEP_MINUTES`) deletes the snapshot, close-ups and clip of events older than `retention_days` (90) since they were last seen, and of dismissed events `dismissed_retention_days` (7) after the decision. The event row stays, so counts, dashboards and the review history remain correct; it is marked `evidence_deleted_at`. Files named by UniShield that no event refers to are deleted once they are a day old. Nothing outside the evidence folder, and no file UniShield did not name itself, is ever deleted.
- **Disk space.** Clips pause while less than `UNISHIELD_EVIDENCE_MIN_FREE_MB` (1024) is free on the evidence disk; snapshots go on, and an event whose snapshot cannot be written is still recorded. `GET /api/v1/policy` reports the space evidence takes, the space left, whether clips are paused, and the latest clean-up.

### Detection rules

The rules every camera applies live in one database row (`site_policies`), edited by owners and administrators on the web app's **Detection rules** page or through `/api/v1/policy` (`app/cv/policy.py`):

- **Switches.** Gender mixing and uniform on or off for the whole site, and the seconds a man and a woman must stay within a camera's distance.
- **Evidence.** Clips on or off, the merge window for repeats (`merge_minutes`, 0–60, 0 turns merging off) and how long evidence is kept (`retention_days`, 1–3650; `dismissed_retention_days`, 0–3650). A shorter retention is applied at once.
- **The uniform in words.** A shirt and up to six allowed trousers, in plain English (normalised to lower case). The built-in words are in the shipped prompt bank; new words are encoded by the SigLIP text encoder, which is loaded on first use. Wording the server cannot encode is refused with 422 before anything is saved.
- **Strictness.** `relaxed`, `balanced` (the calibrated default) or `strict`, or an exact `uniform_threshold` for advanced use.
- **Live and audited.** A saved change is applied to every running pipeline within a frame: thresholds and switches at once, and a new wording discards the uniform looks taken under the old one (gender is kept). Every change is recorded as `policy_updated` with the fields before and after.
- **Preview.** `POST /api/v1/policy/preview` judges the people in a camera's newest analysed frame with a wording that is not saved, one look each, and returns the clean picture with each person's box, gender, uniform verdict and margin.
- **First start.** The row is created from `UNISHIELD_UNIFORM_*`, `UNISHIELD_MIXING_*`, `UNISHIELD_EVIDENCE_CLIPS`, `UNISHIELD_EVENT_MERGE_MINUTES`, `UNISHIELD_EVIDENCE_RETENTION_DAYS` and `UNISHIELD_DISMISSED_RETENTION_DAYS`; from then on those settings are not read.

### Live video speed

The pipeline uses three threads: one reads the camera and keeps only the newest frame, one analyses it and publishes the annotated frame, and one writes evidence. When analysis is slower than the camera, old frames are skipped rather than queued, so the picture stays current. `GET /api/v1/cameras/{id}/status` (administrators and security officers) reports the frame rate, the delay from camera to screen, detection time, the engine in use and skipped frames; the monitoring page shows them live.

The model runs on the fastest inference engine that works on the machine (`app/cv/inference.py`). For Intel laptops and mini PCs, install OpenVINO to use the integrated graphics:

```bash
pip install -e ".[openvino]"
python -m unishield_ml benchmark --compare     # from ml/: measures every engine on this machine
```

For an NVIDIA GPU, replace `onnxruntime` with `onnxruntime-gpu`; on Windows, `onnxruntime-directml` uses any DirectX 12 GPU. The start-up log and the health check name the engine and device in use.

## Database

The schema is managed with Alembic; pending migrations are applied on startup. A database created by the prototype is detected, backed up (`unishield.db.bak-<timestamp>`), cleaned and upgraded automatically. The full schema, integrity rules and migration workflow are described in [docs/database.md](../docs/database.md).

```bash
python -m app.db status                 # current and latest schema revision
python -m app.db upgrade                # apply migrations (backs up SQLite files first)
python -m app.db seed [--students N]    # synthetic demo data (empty database only)
python -m app.db seed --reset           # back up, wipe and re-seed (development only)
alembic revision --autogenerate -m "…"  # author a new migration (then review it)
```

## Configuration

Settings are read from environment variables prefixed `UNISHIELD_`, or from `backend/.env`. See [`.env.example`](.env.example) for the full list.

| Variable | Default | Purpose |
| --- | --- | --- |
| `UNISHIELD_ENVIRONMENT` | `development` | `development`, `test` or `production` |
| `UNISHIELD_LOG_LEVEL` | `INFO` | Root log level |
| `UNISHIELD_LOG_JSON` | `false` | Emit one JSON object per log line |
| `UNISHIELD_SECRET_KEY` | random per start (dev) | Token-signing key; **required** in production, at least 32 characters |
| `UNISHIELD_ACCESS_TOKEN_MINUTES` | `15` | Access-token lifetime |
| `UNISHIELD_REFRESH_TOKEN_DAYS` | `7` | Refresh-token lifetime |
| `UNISHIELD_COOKIE_SECURE` | on in production | Send session cookies over HTTPS only |
| `UNISHIELD_LOGIN_MAX_ATTEMPTS` / `_WINDOW_SECONDS` | `5` / `900` | Failed sign-ins allowed per account and per IP within the window |
| `UNISHIELD_CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Allowed browser origins |
| `UNISHIELD_DATABASE_URL` | `sqlite:///backend/unishield.db` (absolute) | SQLAlchemy database URL |
| `UNISHIELD_DATABASE_AUTO_MIGRATE` | `true` | Apply pending migrations on startup |
| `UNISHIELD_DATABASE_BACKUP_ON_MIGRATE` | `true` | Copy a SQLite file before migrating its data |
| `UNISHIELD_MEDIA_DIR` | `backend/static` | Evidence snapshots, close-ups and clips, served to admin and security at `/api/v1/media/…` |
| `UNISHIELD_CAMERA_ENABLED` | `true` | Open the registered cameras on startup; when `false`, cameras can still be managed but none is opened |
| `UNISHIELD_CAMERA_ID` / `_SOURCE` / `_MIRROR` | `webcam` / `0` / `true` | The camera registered on first start when none exists: key, source (webcam index, stream URL or video file) and mirroring |
| `UNISHIELD_FRAME_WIDTH` / `_HEIGHT` | `640` / `480` | Processing size; frames are scaled to fit inside it, keeping their shape |
| `UNISHIELD_CAMERA_HFOV_DEG` | `70` | Field of view of that first camera's lens; each camera has its own afterwards |
| `UNISHIELD_DETECTOR` | `general` | `general`: pretrained person detector plus per-person recognition, works on any footage. `custom`: a model trained on the policy classes |
| `UNISHIELD_MODELS_DIR` | `<repository>/models` | Where `scripts/download_models.py` puts the models |
| `UNISHIELD_PERSON_MODEL` | `yolox-tiny` | `yolox-nano` (fastest), `yolox-tiny` or `yolox-s` (best for distant people) |
| `UNISHIELD_PERSON_CONFIDENCE` | `0.5` | Minimum person score for a new track |
| `UNISHIELD_MODEL_PATH` | `ml/weights/unishield-yolov8n.onnx` | Custom detector model (`UNISHIELD_DETECTOR=custom`) |
| `UNISHIELD_INFERENCE_ENGINE` | `auto` | `auto`, `onnxruntime`, `openvino` or `opencv`; `auto` picks the fastest that works here |
| `UNISHIELD_INFERENCE_DEVICE` | `auto` | `auto`, `cpu`, `gpu`, `npu`, `cuda`, `directml` or `coreml`; an unavailable choice falls back with a warning |
| `UNISHIELD_INFERENCE_THREADS` | `0` | CPU threads for inference (`0`: the engine decides) |
| `UNISHIELD_INFERENCE_PRECISION` | `auto` | OpenVINO GPU precision: `auto`/`f32` exact, `f16` faster |
| `UNISHIELD_STREAM_JPEG_QUALITY` | `80` | JPEG quality of the live stream |
| `UNISHIELD_RECOGNITION_ENABLED` | `true` | Recognise gender and uniform per person (general detector) |
| `UNISHIELD_RECOGNITION_DEVICE` | `auto` | `auto` uses an Intel GPU or NPU through OpenVINO when available, otherwise the CPU |
| `UNISHIELD_RECOGNITIONS_PER_FRAME` | `2` | People looked at per frame, on a background thread |
| `UNISHIELD_UNIFORM_ENABLED` | `true` | Uniform policy (men only), on first start; then [Detection rules](#detection-rules) |
| `UNISHIELD_UNIFORM_TOP` | `white shirt` | The uniform's top, in words (first start) |
| `UNISHIELD_UNIFORM_BOTTOMS` | `black trousers,grey trousers,dark grey trousers` | Accepted trousers, comma-separated (first start). Other descriptions than the built-in ones need the `text` model bundle |
| `UNISHIELD_UNIFORM_THRESHOLD` | `0.01` | Higher is stricter (first start) |
| `UNISHIELD_MIXING_ENABLED` | `true` | Gender-mixing policy (first start) |
| `UNISHIELD_MIXING_DISTANCE_M` | `5` | A man and a woman closer than this, in metres (the default for new cameras)… |
| `UNISHIELD_MIXING_MIN_SECONDS` | `1` | …for at least this long raise an event (first start) |
| `UNISHIELD_PERSON_HEIGHT_M` | `1.7` | Average body height, the scale of the distance estimate |
| `UNISHIELD_DETECTION_CONFIDENCE` | `0.4` | Custom model: minimum detection score |
| `UNISHIELD_DETECTION_NMS_IOU` | `0.4` | Custom model: overlap above which two boxes count as the same person |
| `UNISHIELD_DETECTION_HEAD_EXPANSION` | `0.45` | Custom model: extend boxes upwards by this share of their height |
| `UNISHIELD_VIOLATION_COOLDOWN_SECONDS` | `60` | Minimum gap between repeated events for the same track (a repeat is counted on the earlier event) |
| `UNISHIELD_EVIDENCE_CLIPS` | `true` | Save a short clip of each event (first start; then [Detection rules](#detection-rules)) |
| `UNISHIELD_EVENT_MERGE_MINUTES` | `5` | Repeats about the same people within this time are merged; `0` turns merging off (first start) |
| `UNISHIELD_EVIDENCE_RETENTION_DAYS` | `90` | Days the evidence of pending and confirmed events is kept (first start) |
| `UNISHIELD_DISMISSED_RETENTION_DAYS` | `7` | Days the evidence of dismissed events is kept after the decision (first start) |
| `UNISHIELD_CLIP_PRE_SECONDS` | `3` | Seconds of video before the event in its clip (0–15) |
| `UNISHIELD_CLIP_POST_SECONDS` | `4` | Seconds of video after the event in its clip (0–15) |
| `UNISHIELD_EVIDENCE_MIN_FREE_MB` | `1024` | Clips pause while less disk space than this is free |
| `UNISHIELD_EVIDENCE_SWEEP_MINUTES` | `60` | Minutes between retention clean-ups (1–1440) |

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Service name, version, environment |
| GET | `/health/live` | Liveness probe (process is up) |
| GET | `/health/ready` | Readiness: database (incl. schema revision), model and cameras ("2 of 3 cameras live"); 503 if the database is down or not migrated |
| POST | `/api/v1/auth/login` | Sign in with email and password; sets the session cookies |
| POST | `/api/v1/auth/refresh` | Rotate the refresh cookie and get a new access token |
| POST | `/api/v1/auth/logout` | Sign out (revokes the refresh token) |
| GET | `/api/v1/auth/me` | The signed-in user |
| PATCH | `/api/v1/auth/me` | Change your display name (not for students) and your interface language (`locale`: `en` or `ur`, everyone) |
| POST | `/api/v1/auth/change-password` | Change your password; signs out every session |
| GET | `/api/v1/auth/sessions` | Your signed-in devices |
| DELETE | `/api/v1/auth/sessions/{id}` | Sign out one of your other devices |
| POST | `/api/v1/auth/sessions/revoke-others` | Sign out every device except this one |
| GET | `/api/v1/auth/activity?limit=` | Recent audit events on your account |
| GET, POST | `/api/v1/users` | List (`role`, `search`, `skip`, `limit`) / create users; owners and admins (admins cannot create owners or admins) |
| GET, PATCH | `/api/v1/users/{id}` | Read / update a user, including role, activation and password reset; owners and admins (only owners change owner and admin accounts) |
| GET | `/api/v1/audit` | Access log (`action`, `user_id`, `skip`, `limit`); owners and admins |
| GET | `/api/v1/violations` | List violations, newest first (`status`, `type`, `skip`, `limit`), with their `facts`, close-ups, clip, repeat count and retention state |
| GET | `/api/v1/violations/summary?since=` | Counts by policy type and status since a time, plus everything still pending (dashboard) |
| POST | `/api/v1/violations/{id}/review?status=` | Set status: `pending`, `confirmed` or `dismissed` |
| — | `/api/v1/attendance_module/...` | Courses, enrollment, sessions, marking, eligibility summaries |
| GET | `/api/v1/attendance/{student_id}` | A student's attendance records |
| GET | `/api/v1/cameras` | Cameras with their live state; admin and security |
| POST | `/api/v1/cameras` | Add a camera (starts at once); owners and admins |
| GET, PATCH, DELETE | `/api/v1/cameras/{id}` | Read / edit (rules, zones and calibration apply live; only source, mirror and on/off restart the camera) / remove a camera; editing and removing for owners and admins |
| GET | `/api/v1/cameras/{id}/stream` | Live annotated MJPEG stream of one camera (503 if it is not running) |
| GET | `/api/v1/cameras/{id}/status` | Live performance of one camera: frame rates, delay, engines, people |
| GET | `/api/v1/cameras/{id}/snapshot` | The camera's current picture without overlays (JPEG), for drawing zones (503 if it is not running) |
| GET | `/api/v1/policy` | The site's detection rules and evidence settings, with evidence storage and the latest clean-up; admin and security |
| PATCH | `/api/v1/policy` | Change them (applied live to every camera, audited); owners and admins |
| POST | `/api/v1/policy/preview` | Judge a running camera's current picture by an unsaved uniform wording; owners and admins |
| GET | `/api/v1/video_feed`, `/api/v1/video_feed/status` | Stream and performance of the default camera (the first one running) |
| GET | `/api/v1/media/{path}` | Evidence image or clip (WebM, with range requests); admin and security only |
| WS | `/ws/live-alerts` | Placeholder echo socket for admin and security; real alerts arrive in Module 16 |

Every endpoint except `/` and `/health/*` requires a signed-in user, and most require a specific role. See [Authentication](../docs/authentication.md) for the permission matrix, token design and production checklist.

### Signing in

```bash
python -m app.db create-owner --email you@example.com --name "Your Name"      # platform owner
python -m app.db create-admin --email it@university.edu --name "IT Office"     # an administrator
python -m app.db seed      # or: demo data with five demo accounts (password UniShield-Demo-2026)
```

The web app signs in with cookies. Scripts and API clients send the access token from the login response as `Authorization: Bearer <token>`; it is valid for 15 minutes.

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

Error messages follow the request's `Accept-Language` header: `ur` returns them in Urdu, anything else in English. The `code` and the response shape never change, and logs stay in English. The catalogue is `app/core/i18n.py`; see [`docs/i18n.md`](../docs/i18n.md).

## Docker

The image is built from the repository root (it bundles the verified model):

```bash
docker build -f backend/Dockerfile -t unishield-backend .
```

It installs the hash-checked dependencies in [`requirements.lock`](requirements.lock), runs as an unprivileged user, keeps data in `/data`, and reports its health through `/health/live`. The complete stack (proxy, web app, API, PostgreSQL) is described in the [deployment guide](../docs/deployment.md).

`requirements.lock` is generated on Linux with the image's Python version. After changing dependencies in `pyproject.toml`, regenerate it with `python scripts/lock_backend.py` (from the repository root; needs Docker). CI fails if the lock no longer installs.

## Quality checks

```bash
pytest                    # full suite; the camera is never opened
pytest --cov              # with coverage
ruff check .              # lint
ruff format --check .     # formatting
alembic check             # models and migrations agree (after alembic upgrade head)
```

To run the API tests against PostgreSQL, point `UNISHIELD_TEST_DATABASE_URL` at a **throwaway** database (it is wiped), for example one started with `docker run -d -p 55432:5432 -e POSTGRES_USER=unishield -e POSTGRES_PASSWORD=unishield -e POSTGRES_DB=unishield_test postgres:17-alpine`:

```bash
UNISHIELD_TEST_DATABASE_URL=postgresql+psycopg://unishield:unishield@localhost:55432/unishield_test pytest
```

CI runs the suite on SQLite and on PostgreSQL 17.

Tests that need the real model weights use the `requires_model` marker and are skipped automatically when the weights have not been downloaded.

## Known limitations

These are tracked in the [project audit](../docs/project-audit.md) and fixed in later modules:

- The sign-in rate limiter is kept in memory per process; it becomes shared (Redis) in Module 16.
- Editing a course regenerates its sessions and discards marked attendance (Module 21).
