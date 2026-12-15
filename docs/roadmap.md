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

## Phase 2 — Academic core

Each module ships backend, frontend and tests together.

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 7 | People management | Students, faculty and administrators; CSV import; search and pagination | ⏳ |
| 8 | Semesters, courses & timetables | Semester entity, timetable engine, course edits that preserve existing attendance | ⏳ |
| 9 | Enrollment & sessions | Theory/lab enrollment, session generation and rescheduling | ⏳ |
| 10 | Attendance marking | Validated statuses, server-side session locking, bulk marking, audit trail | ⏳ |
| 11 | Eligibility engine | Configurable threshold (75% default), correct treatment of unmarked/leave records, explainable results | ⏳ |
| 12 | Reports & student portal | PDF/Excel exports, eligibility reports, student self-service view | ⏳ |

## Phase 3 — AI / ML

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 13 | ML workspace | Dataset configuration, reproducible training/export scripts, experiment tracking | ⏳ |
| 14 | Class taxonomy & evaluation | One class registry shared by training and inference, held-out test set, per-class metrics, leakage check | ⏳ |
| 15 | Inference engine | ONNX Runtime, vectorised post-processing, correct letterboxing, benchmarks | ⏳ |
| 16 | Multi-object tracking | ByteTrack, temporal label smoothing, track lifecycle | ⏳ |
| 17 | Camera management | Camera registry (webcam / RTSP / file), background video worker, reconnection, health status | ⏳ |

## Phase 4 — Policies & real-time

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 18 | Uniform compliance engine | Policy rules, multi-frame confirmation, confidence from the model | ⏳ |
| 19 | Proximity policy engine | Calibration (pixel → metre), zones, minimum duration, per-camera enable/disable | ⏳ |
| 20 | Evidence pipeline | Unique snapshot storage, deduplication, evidence clips, retention | ⏳ |
| 21 | Real-time alerts | Redis pub/sub, authenticated WebSocket push, notifications | ⏳ |
| 22 | Monitoring & review UI | Live camera grid with overlays, review queue with reasons and audit history | ⏳ |

## Phase 5 — Face-recognition attendance

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 23 | Face enrollment & consent | Consent records, capture quality checks, encrypted embeddings | ⏳ |
| 24 | Recognition engine | Face detection and embedding, calibrated match thresholds, basic anti-spoofing | ⏳ |
| 25 | Automated attendance | Camera-to-session linking, automatic marking, instructor review of low-confidence matches | ⏳ |

## Phase 6 — Ship

| # | Module | Scope | Status |
| --- | --- | --- | --- |
| 26 | Analytics dashboard | KPIs, attendance and compliance trends, charts | ⏳ |
| 27 | Administration & governance | Settings UI, policy thresholds, retention, consent management, audit log | ⏳ |
| 28 | End-to-end testing | Playwright E2E, load tests, CV regression suite | ⏳ |
| 29 | Hardening | Security review, performance tuning, observability | ⏳ |
| 30 | Release | Deployment guide, final documentation, **v1.0.0** | ⏳ |

## Release conventions

- **Code releases:** `v0.N.0` after module *N*; `v1.0.0` after module 30. Notes are recorded in [`CHANGELOG.md`](../CHANGELOG.md).
- **Model releases:** `models-r<run>` (for example `models-r17`). These are weight-only releases consumed by `scripts/download_weights.py`.
- **Branching:** all work lands on `main`. Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
