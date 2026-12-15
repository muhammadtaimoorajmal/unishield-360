<div align="center">

# 🛡️ UniShield 360

**Smart Campus Compliance, Monitoring & Attendance Intelligence**

AI-powered campus platform: real-time uniform-compliance and policy monitoring with a custom-trained YOLOv8 detector, face-recognition attendance, and automated exam-eligibility tracking.

[![CI](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/ci.yml/badge.svg)](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/ci.yml)
[![CodeQL](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/codeql.yml/badge.svg)](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/codeql.yml)
[![Docker images](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/docker.yml/badge.svg)](https://github.com/muhammadtaimoorajmal/unishield-360/pkgs/container/unishield-360-backend)
[![Status](https://img.shields.io/badge/status-active%20rebuild-orange)](docs/roadmap.md)
[![Version](https://img.shields.io/github/v/release/muhammadtaimoorajmal/unishield-360?sort=semver&label=version)](https://github.com/muhammadtaimoorajmal/unishield-360/releases)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](backend/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](backend/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](frontend/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-4-06B6D4?logo=tailwindcss&logoColor=white)](frontend/)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-custom%20trained-00FFFF)](ml/)
[![ONNX](https://img.shields.io/badge/ONNX-runtime%20model-005CED?logo=onnx&logoColor=white)](ml/)

[Overview](#-overview) •
[Features](#-features) •
[Screenshots](#-screenshots) •
[Architecture](#-architecture) •
[Quick Start](#-quick-start) •
[Model](#-the-model) •
[Roadmap](#-roadmap) •
[Responsible Use](#-responsible-use)

</div>

---

> [!IMPORTANT]
> **UniShield 360 is being rebuilt module by module** (30 modules, tracked in the [roadmap](docs/roadmap.md)).
> Each module ships as a tagged release. Sections below state honestly what works **today** and what is **planned**.
> The full technical audit that started the rebuild is in [`docs/project-audit.md`](docs/project-audit.md).

## 📌 Overview

Universities that run dress codes, conduct policies and strict attendance rules still enforce them by hand. Guards inspect uniforms at gates, staff watch CCTV, and instructors keep paper registers that are later added up to decide who may sit the final exam.

UniShield 360 combines these jobs in one platform, built on three pillars:

1. **Gender-mixing policy monitoring.** Where campus policy separates male and female students, cameras detect a man and a woman staying within a configurable distance of each other (5 m by default), including walking together, and capture evidence of both people for review.
2. **Uniform compliance for male students.** The dress code is checked for men only: a white shirt with grey or black trousers is compliant, anything else is flagged. Female students are never flagged for uniform.
3. **Enterprise-grade attendance.** Courses, timetables and enrollment, face-recognition attendance from classroom cameras, and an eligibility engine that tracks every student against the exam threshold (75% by default).

Every rule is configurable per institution and can be switched off, and every camera detection is a **flag for human review**, never an automatic penalty. The full product definition is in [`docs/product.md`](docs/product.md).

## ✨ Features

| Module | Capability | Status |
| --- | --- | --- |
| 👥 **Gender-mixing monitoring** | Detects male/female pairs within the configured distance and duration, captures both people, sends the event to the security review queue | 🟡 Prototype: pixel-distance rule; metric (5 m) calibration, duration and walking-together detection in Module 13 |
| 🎽 **Uniform compliance (men only)** | White shirt + grey/black trousers for male students; other combinations flagged with snapshot evidence | 🟡 Prototype: class decoding fixed in v0.2.0; garment classes pending the taxonomy review ([audit §4](docs/project-audit.md#4-computer-vision-pipeline)) |
| 📋 **Attendance management** | Courses, automatic N-week timetable generation, theory/lab enrollment, per-session marking | 🟢 Working (manual marking) |
| 🎓 **Exam eligibility** | Per-course and per-component attendance percentage with eligibility bands | 🟢 Working (correctness fixes planned) |
| 🧑‍💼 **Security review** | Review queue with evidence viewer, status and policy filters; confirm, dismiss or reopen with undo; the reviewer and time are recorded | 🟢 Working (v0.6.0) |
| 🙂 **Face-recognition attendance** | Automatic attendance from classroom cameras, with an instructor review queue for low-confidence matches | ⚪ Planned (Modules 18–20) |
| 🔐 **Authentication & roles** | Sign-in with Argon2id passwords, rotating refresh tokens in HttpOnly cookies, CSRF and brute-force protection; Owner / Admin / Faculty / Security / Student permissions on every endpoint ([details](docs/authentication.md)) | 🟢 Working (v0.4.0) |
| 🗝 **Access governance** | A platform owner above administrators: only the owner grants or withdraws administrator access. Access log of every sign-in and account change; signed-in devices with remote sign-out; profile and recent activity for every user | 🟢 Working (v0.7.0) |
| 🌐 **English & Urdu** | The complete interface and API error messages in English and Urdu: right-to-left layout, Nastaliq typeface, dates and numbers in the user's language; each account keeps its language on every device ([details](docs/i18n.md)) | 🟢 Working (v0.8.0) |
| ⚡ **Real-time alerts** | WebSocket push of new events to the dashboard | ⚪ Planned (Module 16) |
| 🖥 **Web app** | Role-aware dashboard, live monitoring, review queue, attendance workspace, student directory, user management; light and dark themes; built for desktop browsers ([frontend](frontend/README.md)) | 🟢 Working (v0.6.0) |
| 🐳 **Containerized deployment** | Signed multi-architecture images on GitHub Packages; one-command Compose stack with PostgreSQL and an HTTPS-capable proxy ([guide](docs/deployment.md)) | 🟢 Working (v0.5.0) |

## 📸 Screenshots

All screenshots use the synthetic demo data from `python -m app.db seed`; no real students appear.

| Security dashboard | Review queue |
| --- | --- |
| ![Dashboard with today's gender-mixing and uniform alerts, latest events and system health](docs/images/dashboard.png) | ![Review queue with evidence cards to confirm or dismiss](docs/images/review-queue.png) |
| **Exam eligibility** | **Dark theme** |
| ![Course eligibility table with eligible, at-risk and not-eligible bands](docs/images/eligibility.png) | ![The dashboard in the dark theme](docs/images/dashboard-dark.png) |
| **Access log (platform owner)** | **Account security** |
| ![Access log showing sign-ins, accounts created, a role change and a deactivation, with who did it and from where](docs/images/access-log.png) | ![Account page with profile, password, signed-in devices and recent activity](docs/images/account.png) |
| **Urdu interface (right to left)** | **Sign-in in Urdu** |
| ![The dashboard in Urdu: right-to-left layout and Nastaliq typeface](docs/images/dashboard-ur.png) | ![The sign-in page in Urdu, with the English / Urdu switch](docs/images/login-ur.png) |

<details>
<summary>Sign-in page</summary>

![Sign-in page](docs/images/login.png)

</details>

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph Edge["📹 Camera layer"]
        CAM[Webcam / IP camera]
    end

    subgraph Backend["⚙️ Backend · FastAPI"]
        CV["CV pipeline (background thread)<br/>YOLOv8n (ONNX) → tracker → policy rules"]
        API["REST API<br/>config · logging · health checks"]
        STREAM[MJPEG live stream]
    end

    subgraph Data["🗄 Storage"]
        DB[(SQL database)]
        SNAP[[Evidence snapshots]]
    end

    subgraph Frontend["🖥 Frontend · Next.js"]
        UI[Dashboard · Live cameras · Violations · Attendance]
    end

    CAM --> CV
    CV -->|violation events| DB
    CV --> SNAP
    CV --> STREAM
    API <--> DB
    UI <-->|HTTP / JSON| API
    UI <-->|video| STREAM
```

The target architecture covers authentication, PostgreSQL, a separate video worker, Redis-backed real-time alerts and face recognition. It is described in [`docs/architecture.md`](docs/architecture.md).

### Tech stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, Lucide icons, Sonner |
| **Backend** | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 / pydantic-settings, PyJWT, Argon2, pytest, Ruff |
| **Computer vision** | OpenCV, YOLOv8n (custom-trained, exported to ONNX), centroid tracking (ByteTrack planned) |
| **Model training** | Ultralytics YOLOv8 on Google Colab ([details](ml/README.md)) |
| **Database** | SQLite (development) or PostgreSQL 17, with Alembic migrations |

## 📁 Project structure

```text
unishield-360/
├── backend/                 FastAPI service
│   ├── app/
│   │   ├── main.py          Application factory and lifespan
│   │   ├── core/            Settings, logging, middleware, errors, security, rate limiting
│   │   ├── api/             Auth dependencies; routes: health, auth, users, media, violations, attendance, stream
│   │   ├── db/              Engine, Alembic migrations, demo seed, `python -m app.db` CLI
│   │   ├── models/          SQLAlchemy ORM models
│   │   ├── schemas/         Pydantic request/response models
│   │   ├── services/        Authentication, timetable generation, eligibility
│   │   └── cv/              Detector, tracker, proximity rule, video pipeline
│   ├── tests/               pytest suite
│   └── pyproject.toml       Dependencies and tool configuration
├── frontend/                Next.js web application
│   └── src/
│       ├── app/             Pages: dashboard, monitoring, review queue, attendance, students, users, account
│       ├── components/      Design system (ui/), app shell, auth, theme, brand
│       └── lib/             Typed API client, data hooks, formatting, access rules
├── ml/                      Machine-learning workspace
│   ├── weights/             Model weights (downloaded, not committed) + checksums
│   └── tools/               Dataset collection utilities
├── deploy/                  Reverse-proxy configuration (Caddy)
├── scripts/                 Developer utilities (weight download, dependency lock)
├── docs/                    Product, architecture, deployment, authentication, languages, database, roadmap, audit
├── .github/                 CI, CodeQL, Docker publishing, Dependabot, issue & PR templates
├── compose.yaml             The complete stack: proxy, web app, API, PostgreSQL
└── .env.example             Settings for the Compose stack
```

## 🚀 Quick Start

### Option A · Docker (recommended)

Runs the web app, API, PostgreSQL and a reverse proxy with one command. Requires Docker with Compose v2.

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
cp .env.example .env          # set UNISHIELD_SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d
docker compose exec backend python -m app.db seed      # demo data, or: create-owner / create-admin
```

Open **<http://localhost:8080>**. Production setup (HTTPS, IP cameras, backups) is described in the [deployment guide](docs/deployment.md).

### Option B · From source (development, USB webcam)

#### Prerequisites

- **Python** 3.12+ (developed on 3.13)
- **Node.js** 20+ and npm
- Optional: a webcam or video source (set `UNISHIELD_CAMERA_ENABLED=false` to run without one)

#### 1. Clone and download the model

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
python scripts/download_weights.py        # fetches + verifies ml/weights/unishield-yolov8n.onnx
```

#### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m app.db seed                    # optional: synthetic demo data (no real students)
uvicorn app.main:app --reload            # http://localhost:8000  ·  docs at /docs
```

Sign in with one of the demo accounts the seed prints (password `UniShield-Demo-2026`), or create real accounts. The platform owner controls who is an administrator; administrators manage everyone else:

```bash
python -m app.db create-owner --email you@example.com --name "Your Name"          # platform owner
python -m app.db create-admin --email it@university.edu --name "IT Office"        # administrator
```

| Demo account | Role | Sees |
| --- | --- | --- |
| `owner@example.edu` | Platform owner | Everything, and grants or withdraws administrator access |
| `admin@example.edu` | Administrator | Everything except owner and administrator accounts |
| `faculty@example.edu` | Faculty | Attendance and eligibility |
| `security@example.edu` | Security officer | Live cameras and policy events |
| `student@example.edu` | Student | Own attendance |

The database schema is created and migrated automatically on startup (Alembic). An existing prototype database is backed up and upgraded in place; see [docs/database.md](docs/database.md).

Configuration is read from `UNISHIELD_*` environment variables or `backend/.env`; every option is listed in [`backend/.env.example`](backend/.env.example). Health checks are served at `/health/live` and `/health/ready`. See the [backend README](backend/README.md) for details and for running the tests.

#### 3. Frontend

```bash
cd frontend
npm install
npm run dev                              # http://localhost:3000
```

Open the web app on `localhost` (not `127.0.0.1`) so it talks to the API on the same host name, which the session cookies require. To point the web app at another API address, set `NEXT_PUBLIC_API_URL` (see [`frontend/.env.example`](frontend/.env.example)).

## 🧠 The model

UniShield uses a **custom YOLOv8n detector trained on a project-specific dataset** (Ultralytics 8.4.75, 50 epochs, 640 px, fine-tuned from the previous training run).

| Property | Value |
| --- | --- |
| Architecture | YOLOv8n (depth 0.33, width 0.25) · input 640 × 640 |
| Classes (7) | `Civilian`, `Formal`, `Org Shirt`, `Uniform`, `Male_Compliant`, `Male_Violation`, `Female` |
| Runtime format | ONNX (12.3 MB), output tensor `(1, 11, 8400)` |
| Reported validation | P 0.999 · R 0.9996 · mAP50 0.995 · mAP50-95 0.982 |

> [!WARNING]
> These validation numbers come from the training run and have **not yet been confirmed on an independent test set**. Near-perfect scores from the very first epoch point to possible overlap between training and validation data. Module 9 adds a proper held-out evaluation. See the [model card](ml/README.md).

## 🗺 Roadmap

The rebuild is split into **6 phases and 30 modules**. Every module is a tagged release (`v0.N.0`), and Module 30 ships **v1.0.0**.

| Phase | Modules | Focus | Status |
| --- | --- | --- | --- |
| 1 · Foundation | 1 – 6 | Repository, backend architecture, database & migrations, auth, CI/CD & Docker, frontend redesign foundation | ✅ Complete |
| 2 · Platform | 7 – 8 | Platform owner & access governance, English and Urdu | ✅ Complete |
| 3 · Vision control room | 9 – 17 | Class taxonomy & evaluation, ONNX Runtime inference, ByteTrack, camera workers, gender-mixing and uniform engines, evidence, real-time alerts, live control room | ⏳ |
| 4 · Face attendance | 18 – 20 | Consent-based enrollment, recognition engine, automated attendance with review | ⏳ |
| 5 · Academic core | 21 – 25 | Semesters & timetables, people & enrollment, attendance marking, eligibility, reports & student portal | ⏳ |
| 6 · Ship | 26 – 30 | Analytics, governance, end-to-end testing, hardening, v1.0.0 | ⏳ |

The module-by-module plan is in [`docs/roadmap.md`](docs/roadmap.md), and the change history in [`CHANGELOG.md`](CHANGELOG.md).

## ⚖️ Responsible use

UniShield 360 processes images of people, and some of its features involve sensitive inferences. The project follows these principles:

- **Flags, not verdicts.** Computer-vision output is never used to take automatic action against a person. Every uniform or proximity event goes to a human reviewer, who can dismiss it.
- **Configurable policies.** Each monitoring policy can be tuned or switched off entirely to match the institution's rules.
- **Consent for biometrics.** Face recognition (planned) will require explicit enrollment consent, encrypted storage of templates and a non-biometric fallback.
- **Data minimisation.** Evidence snapshots and biometric data will follow configurable retention limits.
- **Institutional approval.** Deployments must be approved by the institution and comply with local privacy and data-protection law.

## 🤝 Contributing

Contributions, issues and suggestions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md) first. To report a vulnerability, follow [SECURITY.md](SECURITY.md).

## 📄 License

Released under the **GNU Affero General Public License v3.0**; see [LICENSE](LICENSE). The model was trained with [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics), which is also AGPL-3.0.

<div align="center">
<sub>Built by <a href="https://github.com/muhammadtaimoorajmal">Muhammad Taimoor Ajmal</a></sub>
</div>
