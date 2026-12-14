<div align="center">

# 🛡️ UniShield 360

**Smart Campus Compliance, Monitoring & Attendance Intelligence**

AI-powered campus platform: real-time uniform-compliance and policy monitoring with a custom-trained YOLOv8 detector, face-recognition attendance, and automated exam-eligibility tracking.

[![Status](https://img.shields.io/badge/status-active%20rebuild-orange)](docs/roadmap.md)
[![Version](https://img.shields.io/github/v/release/muhammadtaimoorajmal/unishield-360?sort=semver&label=version)](https://github.com/muhammadtaimoorajmal/unishield-360/releases)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](backend/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](backend/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](frontend/)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-custom%20trained-00FFFF)](ml/)
[![ONNX](https://img.shields.io/badge/ONNX-runtime%20model-005CED?logo=onnx&logoColor=white)](ml/)

[Overview](#-overview) •
[Features](#-features) •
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

UniShield 360 combines these jobs in one platform:

- **Computer vision** watches camera feeds and **flags** potential policy issues for human review.
- An **academic core** manages courses, timetables, enrollments and attendance.
- An **eligibility engine** works out each student's standing against the institution's attendance threshold (75% by default).

## ✨ Features

| Module | Capability | Status |
| --- | --- | --- |
| 🎽 **Uniform compliance** | Custom YOLOv8n detector (7 classes) runs on live video; non-compliant detections are logged with snapshot evidence | 🟡 Prototype: class decoding fixed in v0.2.0; garment classes pending the taxonomy review ([audit §4](docs/project-audit.md#4-computer-vision-pipeline)) |
| 👥 **Proximity policy monitoring** | Tracks individuals and evaluates configurable proximity rules; events go to an admin review queue | 🟡 Prototype: pixel-distance rule, calibration planned |
| 📋 **Attendance management** | Courses, automatic N-week timetable generation, theory/lab enrollment, per-session marking | 🟢 Working (manual marking) |
| 🎓 **Exam eligibility** | Per-course and per-component attendance percentage with eligibility bands | 🟢 Working (correctness fixes planned) |
| 🧑‍💼 **Admin review** | Confirm or dismiss flagged events with snapshot evidence | 🟡 Basic |
| 🙂 **Face-recognition attendance** | Automatic attendance from classroom cameras, with an instructor review queue for low-confidence matches | ⚪ Planned (Modules 23–25) |
| 🔐 **Authentication & roles** | Admin / Faculty / Student access control | ⚪ Planned (Module 4) |
| ⚡ **Real-time alerts** | WebSocket push of new events to the dashboard | ⚪ Planned (Module 21) |
| 🐳 **Containerized deployment** | Docker images published to GitHub Packages, one-command Compose stack | ⚪ Planned (Module 5) |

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
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript |
| **Backend** | Python 3.12+, FastAPI, SQLAlchemy 2, Pydantic 2 / pydantic-settings, pytest, Ruff |
| **Computer vision** | OpenCV, YOLOv8n (custom-trained, exported to ONNX), centroid tracking (ByteTrack planned) |
| **Model training** | Ultralytics YOLOv8 on Google Colab ([details](ml/README.md)) |
| **Database** | SQLite (development) with Alembic migrations; PostgreSQL-ready (verified from Module 5) |

## 📁 Project structure

```text
unishield-360/
├── backend/                 FastAPI service
│   ├── app/
│   │   ├── main.py          Application factory and lifespan
│   │   ├── core/            Settings, logging, middleware, error handling
│   │   ├── api/routes/      Health, users, violations, attendance, stream
│   │   ├── db/              Engine, Alembic migrations, demo seed, `python -m app.db` CLI
│   │   ├── models/          SQLAlchemy ORM models
│   │   ├── schemas/         Pydantic request/response models
│   │   ├── services/        Timetable generation, eligibility
│   │   └── cv/              Detector, tracker, proximity rule, video pipeline
│   ├── tests/               pytest suite
│   └── pyproject.toml       Dependencies and tool configuration
├── frontend/                Next.js web application
│   └── src/app/             Pages: dashboard, cameras, violations, attendance
├── ml/                      Machine-learning workspace
│   ├── weights/             Model weights (downloaded, not committed) + checksums
│   └── tools/               Dataset collection utilities
├── scripts/                 Developer utilities (e.g. weight download)
├── docs/                    Architecture, database, roadmap, audit
└── .github/                 Issue & pull-request templates
```

## 🚀 Quick Start

### Prerequisites

- **Python** 3.12+ (developed on 3.13)
- **Node.js** 20+ and npm
- Optional: a webcam or video source (set `UNISHIELD_CAMERA_ENABLED=false` to run without one)

### 1. Clone and download the model

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
python scripts/download_weights.py        # fetches + verifies ml/weights/unishield-yolov8n.onnx
```

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m app.db seed                    # optional: synthetic demo data (no real students)
uvicorn app.main:app --reload            # http://127.0.0.1:8000  ·  docs at /docs
```

The database schema is created and migrated automatically on startup (Alembic). An existing prototype database is backed up and upgraded in place; see [docs/database.md](docs/database.md).

Configuration is read from `UNISHIELD_*` environment variables or `backend/.env`; every option is listed in [`backend/.env.example`](backend/.env.example). Health checks are served at `/health/live` and `/health/ready`. See the [backend README](backend/README.md) for details and for running the tests.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev                              # http://localhost:3000
```

## 🧠 The model

UniShield uses a **custom YOLOv8n detector trained on a project-specific dataset** (Ultralytics 8.4.75, 50 epochs, 640 px, fine-tuned from the previous training run).

| Property | Value |
| --- | --- |
| Architecture | YOLOv8n (depth 0.33, width 0.25) · input 640 × 640 |
| Classes (7) | `Civilian`, `Formal`, `Org Shirt`, `Uniform`, `Male_Compliant`, `Male_Violation`, `Female` |
| Runtime format | ONNX (12.3 MB), output tensor `(1, 11, 8400)` |
| Reported validation | P 0.999 · R 0.9996 · mAP50 0.995 · mAP50-95 0.982 |

> [!WARNING]
> These validation numbers come from the training run and have **not yet been confirmed on an independent test set**. Near-perfect scores from the very first epoch point to possible overlap between training and validation data. Module 14 adds a proper held-out evaluation. See the [model card](ml/README.md).

## 🗺 Roadmap

The rebuild is split into **6 phases and 30 modules**. Every module is a tagged release (`v0.N.0`), and Module 30 ships **v1.0.0**.

| Phase | Modules | Focus | Status |
| --- | --- | --- | --- |
| 1 · Foundation | 1 – 6 | Repository, backend architecture, database & migrations, auth, CI/CD & Docker, frontend redesign foundation | 🔄 In progress (Modules 1–3 ✅) |
| 2 · Academic core | 7 – 12 | People, semesters & timetables, enrollment, attendance, eligibility, reports | ⏳ |
| 3 · AI / ML | 13 – 17 | Reproducible training, class taxonomy & evaluation, ONNX Runtime inference, ByteTrack, camera workers | ⏳ |
| 4 · Policies & real-time | 18 – 22 | Uniform & proximity engines, evidence pipeline, WebSocket alerts, monitoring & review UI | ⏳ |
| 5 · Face attendance | 23 – 25 | Consent-based enrollment, recognition engine, automated attendance with review | ⏳ |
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
