# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Each `0.N.0` release corresponds to roadmap module *N* (see [`docs/roadmap.md`](docs/roadmap.md)).

## [Unreleased]

## [0.2.0] — 2026-12-14 · Module 2: Backend architecture

### Added

- `backend/app/` package with an application factory (`create_app`) and a lifespan that creates tables, starts the video pipeline and shuts everything down cleanly.
- Typed configuration (`pydantic-settings`): every option can be set through a `UNISHIELD_*` environment variable or `backend/.env`; all paths are absolute, so the server runs from any directory. `backend/.env.example` documents each option.
- Structured logging with a request ID on every line, and optional JSON output (`UNISHIELD_LOG_JSON`).
- Request-ID middleware: every response carries `X-Request-ID`, and a safe incoming ID is reused.
- Consistent error responses (`detail`, `code`, `request_id`) for HTTP errors, validation errors (422), database conflicts (409) and unhandled exceptions (500).
- Health endpoints: `GET /health/live` and `GET /health/ready` (database, model and camera status).
- `UNISHIELD_CAMERA_ENABLED` to run the API without a camera, and support for stream URLs or video files as the camera source.
- `pyproject.toml` with pinned version ranges, dev extras, and pytest, coverage and Ruff configuration.
- Test suite: 86 tests (96% coverage) for configuration, middleware, errors, health, users, violations, attendance, services and the CV pipeline. Tests never open a camera; the pipeline is exercised with a generated video file.

### Changed

- Code reorganised into layers: `core/`, `db/`, `models/`, `schemas/`, `services/`, `cv/` and `api/routes/`. Timetable generation and eligibility moved out of the route handlers into services.
- The camera is opened in a background thread after startup rather than when the module is imported. The pipeline reconnects after camera failures and reports its status.
- The MJPEG stream encodes each frame once and sends only new frames, instead of busy-looping for every viewer.
- Status values for attendance, sessions and violation reviews are validated (422 on invalid input); missing courses and students return 404.
- CORS is limited to configured origins instead of allowing every origin.
- Timestamps use timezone-aware `datetime.now(UTC)` internally (stored as naive UTC, unchanged).
- API paths are unchanged, so the existing frontend keeps working.

### Fixed

- **Class decoding (A-22):** `cv2.minMaxLoc` returns `(x, y)`; the prototype read the wrong coordinate, so every detection was decoded as class 0 (`Female`) and no uniform or proximity event could ever be logged. All 7 classes are now decoded; garment classes are marked *policy pending* until Module 14.
- `POST /api/v1/users` always failed because the schema contained a field that is not a database column (A-06).
- Snapshot filenames dropped the day of the month and could overwrite each other; they now include the full date, microseconds and a random suffix (A-05).
- Evidence snapshots are taken after all overlays are drawn, so they show the same boxes the operator saw.
- Creating a single session no longer creates attendance records for students whose enrollment type does not cover it.
- Creating a course with an existing code returns 409 instead of 500.

### Removed

- The prototype modules `main.py`, `database.py`, `models.py`, `schemas.py`, `routers/`, `cv_pipeline/` and `requirements.txt`, replaced by the `app/` package and `pyproject.toml`.

## [0.1.0] — 2026-12-14 · Module 1: Repository bootstrap

### Added

- Professional repository layout with top-level `backend/`, `frontend/`, `ml/`, `scripts/`, `docs/` and `.github/`.
- `scripts/download_weights.py`: downloads model weights from the `models-r17` GitHub Release and verifies their SHA-256 checksums.
- `ml/README.md` model card: architecture, the 7-class taxonomy, the training configuration recovered from the checkpoint, metrics and their caveats, limitations.
- Documentation: `docs/architecture.md`, `docs/roadmap.md` (30-module plan), `docs/project-audit.md` (technical audit and issue register).
- Community health files: `LICENSE` (AGPL-3.0), `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `SECURITY.md`, issue forms, pull-request template.
- Repository hygiene: root `.gitignore` (keeps databases, weights, secrets and media out of git), `.gitattributes`, `.editorconfig`.

### Changed

- Model weights moved from `UniShield_AI_Training/runs/weights/` and `backend/cv_pipeline/detectors/weights/` to `ml/weights/`, with descriptive file names (`unishield-yolov8n.*`).
- `PersonDetector` now finds the model relative to the repository rather than the working directory, accepts an explicit path or the `UNISHIELD_MODEL_PATH` environment variable, and logs a clear warning when the model is missing.
- The dataset collection tool moved from `backend/data_collector.py` to `ml/tools/collect_frames.py`.
- README rewritten so that working, prototype and planned features are clearly labelled.

### Removed

- Unused third-party weights: YOLOv4-tiny (COCO) and the Caffe gender classifier (~70 MB), along with their download scripts.
- Obsolete scripts: a broken seed script, an ad-hoc migration, scratch test scripts and an empty `test.db`.
- Orphaned bytecode from deleted classifiers and unused `create-next-app` assets.

[Unreleased]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/muhammadtaimoorajmal/unishield-360/releases/tag/v0.1.0
