# Roadmap

UniShield 360 is being rebuilt in **30 modules** across **6 phases**. Each module is a self-contained unit of work: it is planned, implemented, tested and released as a version tag `v0.N.0`. Module 30 releases **v1.0.0**.

**Legend:** ✅ done · 🔄 in progress · ⏳ planned

What the finished product must do, including the gender-mixing, men-only uniform and face-attendance rules that the AI modules implement, is defined in [`product.md`](product.md). If a module turns out to need more room, it is split, and the module count may grow beyond 30.

## Phase 1 — Foundation

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 1 | Repository bootstrap | Professional layout, cleanup of dead code and unused weights, weights moved to GitHub Releases with checksums, documentation, community files, issue/PR templates | ✅ `v0.1.0` |
| 2 | Backend architecture | `app/` package, application factory, typed settings and `.env`, structured logging, error handling, lifespan management, health checks | ✅ `v0.2.0` |
| 3 | Database redesign | Constraints and enums enforced in the schema, Alembic migrations with automatic upgrade of prototype databases, PostgreSQL-ready models, synthetic seed data | ✅ `v0.3.0` |
| 4 | Authentication & roles | Argon2id passwords, JWT access tokens with rotating refresh tokens in HttpOnly cookies, CSRF protection, brute-force limiting, Admin / Faculty / Security / Student permissions on every endpoint, authenticated evidence media, sign-in screen | ✅ `v0.4.0` |
| 5 | Quality gates & CI/CD | GitHub Actions CI (SQLite and PostgreSQL, two Python versions, frontend type-check/lint/build), CodeQL, Dependabot, hash-locked dependencies, Docker images with SBOM and provenance on GitHub Packages, Compose stack with reverse proxy | ✅ `v0.5.0` |
| 6 | Frontend foundation | Complete visual redesign: Tailwind CSS 4 design system, component library, role-aware app shell, light and dark themes, sign-in, dashboard, review queue, live monitoring, attendance workspace, students, users and account pages | ✅ `v0.6.0` |

## Phase 2 — Platform

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 7 | Platform owner & access governance | Platform-owner role above administrators (only the owner grants or withdraws administrator access), audit trail of every sign-in and account change with an access-log screen, profile editing, signed-in devices with remote sign-out, recent account activity | ✅ `v0.7.0` |
| 8 | Internationalisation | English and Urdu only: complete Urdu translation with right-to-left layout and Nastaliq typography, per-user language preference, locale-aware dates and numbers, Urdu API error messages | ✅ `v0.8.0` |

## Phase 3 — Vision control room

The highest-priority product capability: an administrator or security officer watches every camera from one screen, with gender-mixing and uniform detections drawn live and raised as alerts. Development and demonstrations start on a laptop webcam; IP cameras (RTSP) follow without code changes. Live speed is a hard requirement in every module of this phase.

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 9 | Class taxonomy & evaluation | One class registry shared by training and inference, the meaning of every class, held-out test set, per-class metrics, leakage check, reproducible training and export scripts | ✅ `v0.9.0` |
| 10 | Inference engine | ONNX Runtime with hardware acceleration where available, frame skipping under load, frames-per-second targets checked by the benchmark (vectorised decoding and training-identical letterboxing shipped early, in v0.9.0) | ✅ `v0.10.0` |
| 11 | Perception engine | Pretrained YOLOX person detection, ByteTrack tracking, SigLIP gender and uniform recognition on a background thread with multi-look evidence (one bad frame never flips a decision), gender mixing in metres with a minimum duration, aspect-preserving frames, scenario runner on real footage, checksum-verified model downloads | ✅ `v0.11.0` |
| 12 | Camera management | Camera registry (webcam / RTSP / video file) managed in the web app, one pipeline per camera with shared models, changes applied without a restart, stream passwords masked everywhere, automatic reconnection, per-camera live state, frame rate and health | ✅ `v0.12.0` |
| 13 | Gender-mixing engine | Per-camera calibration (field of view and a correction from a measured reference distance; mounting height is not needed, because distances are measured from people's own height), per-camera rules and mixing distance applied live, watch and ignore zones drawn on the camera's picture, walking-together detection from shared movement, a close-up of each person involved, translatable event details (the 5 m distance and minimum duration shipped early, in v0.11.0) | ✅ `v0.13.0` |
| 14 | Uniform engine (men only) | Detection rules edited in the web app by administrators: the uniform in plain words, named strictness levels, site-wide rule switches and the mixing minimum time, applied live to every camera and audited; a preview that judges a running camera's people with an unsaved wording; the text encoder loaded only when needed (per-camera exceptions shipped in v0.13.0; multi-look confirmation and the word-based uniform in v0.11.0) | ✅ `v0.14.0` |
| 15 | Evidence pipeline | A short clip of the seconds before and after each event, played in the review queue; repeats of the same people merged into one event (same track, or a person who just reappeared and looks the same, calibrated on local footage), retention set on the Detection rules page with automatic clean-up that keeps the event on record, orphan clean-up, a low-disk guard, and an event kept even when its snapshot cannot be written (unique snapshot names and close-ups shipped earlier) | ✅ `v0.15.0` |
| 16 | Real-time alerts | Authenticated WebSocket push, on-screen and audible alerts, per-role notification rules | ⏳ |
| 17 | Control room | Live multi-camera grid with overlays, alert feed, full-screen camera view, review queue with reasons and history | ⏳ |

## Phase 4 — Face-recognition attendance

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 18 | Face enrollment & consent | Consent records, guided capture with quality checks, encrypted face templates, non-biometric fallback | ⏳ |
| 19 | Recognition engine | Face detection and embedding, calibrated match thresholds, liveness (anti-spoofing) checks | ⏳ |
| 20 | Automated attendance | Camera-to-session linking, automatic marking, instructor review of low-confidence matches | ⏳ |

## Phase 5 — Academic core

Each module ships backend, frontend and tests together.

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 21 | Semesters, courses & timetables | Semester entity, timetable engine, course edits that preserve existing attendance | ⏳ |
| 22 | People & enrollment | Departments and programmes, CSV bulk import of students and faculty, theory/lab enrollment, session generation and rescheduling | ⏳ |
| 23 | Attendance marking | Server-side session locking, bulk marking, corrections with an audit trail | ⏳ |
| 24 | Eligibility engine | Configurable threshold (75% default), correct treatment of unmarked and leave records, explainable results | ⏳ |
| 25 | Reports & student portal | PDF and Excel exports, eligibility reports, student self-service view of their own attendance | ⏳ |

## Phase 6 — Ship

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 26 | Analytics dashboard | KPIs, attendance and compliance trends, charts | ⏳ |
| 27 | Institution settings & governance | Institution profile and branding, policy thresholds, retention, consent management | ⏳ |
| 28 | End-to-end testing | Playwright E2E suite in CI, load tests, CV regression suite | ⏳ |
| 29 | Hardening | Security review, performance tuning, observability | ⏳ |
| 30 | Release | Installation and operations guides, final documentation, **v1.0.0** | ⏳ |

### Changes to this plan

- **After Module 6 (v0.7.0):** the vision control room moved ahead of the academic core because gender-mixing and uniform monitoring are the product's main purpose. Internationalisation (English and Urdu) became Module 8, and the platform-owner role was added as Module 7. People management merged into Module 22. The web application targets desktop browsers; phone layouts are kept usable but are not a goal before v1.0.0.
- **Module 11 (v0.11.0):** testing on real footage showed that the custom detector's policy classes never fired (0 of 31 scenario checks). Module 11 grew from tracking alone into a complete perception engine built on pretrained, openly licensed models, which needs no institution data to work (31 of 31 checks). The metric distance and minimum duration planned for Module 13, and the multi-look confirmation planned for Module 14, shipped with it; those modules now focus on per-camera calibration, zones and administration from the web app.

## Release conventions

- **Code releases:** `v0.N.0` after module *N*; `v1.0.0` after module 30. Notes are recorded in [`CHANGELOG.md`](../CHANGELOG.md).
- **Model releases:** `models-r<run>` (for example `models-r17`). These are weight-only releases consumed by `scripts/download_models.py`. Third-party models (YOLOX, SigLIP) are downloaded from their publishers at pinned versions with checksums.
- **Branching:** all work lands on `main`. Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
