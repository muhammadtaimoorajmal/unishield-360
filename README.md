<div align="center">

# UniShield 360

Campus compliance, monitoring and attendance intelligence.<br/>
**One platform that watches campus cameras for gender-mixing and uniform-policy situations, and runs attendance and exam eligibility, in English and Urdu.**

[![CI](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/ci.yml/badge.svg)](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/ci.yml)
[![CodeQL](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/codeql.yml/badge.svg)](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/codeql.yml)
[![Docker images](https://github.com/muhammadtaimoorajmal/unishield-360/actions/workflows/docker.yml/badge.svg)](https://github.com/muhammadtaimoorajmal/unishield-360/pkgs/container/unishield-360-backend)
[![Version](https://img.shields.io/github/v/release/muhammadtaimoorajmal/unishield-360?sort=semver&label=version)](https://github.com/muhammadtaimoorajmal/unishield-360/releases)
[![Status](https://img.shields.io/badge/status-pre--release-orange)](docs/roadmap.md)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](#licensing)

[![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](backend/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](backend/)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)](frontend/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind%20CSS-4-06B6D4?logo=tailwindcss&logoColor=white)](frontend/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](docs/database.md)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-custom%20trained-00FFFF)](ml/)
[![ONNX](https://img.shields.io/badge/ONNX-runtime%20model-005CED?logo=onnx&logoColor=white)](ml/)

[Why UniShield](#why-unishield-360) ·
[Capabilities](#capabilities) ·
[Screenshots](#screenshots) ·
[How it works](#how-it-works) ·
[Get started](#get-started) ·
[Model](#the-detection-model) ·
[Documentation](#documentation) ·
[Roadmap](#roadmap) ·
[Licensing](#licensing)

</div>

---

> [!NOTE]
> **Pre-release, version 0.10.** The platform core (accounts and roles, access governance, English and Urdu, the review queue, attendance and eligibility, containerised deployment) works today. The live vision features are being completed module by module towards **v1.0**. Every capability's status is stated in the [table below](#capabilities) and in the [roadmap](docs/roadmap.md).

## Why UniShield 360

Universities that run dress codes, conduct policies and strict attendance rules still enforce them by hand. Guards inspect uniforms at the gate, staff watch CCTV walls, and instructors keep paper registers that are added up at the end of term to decide who may sit the final exam.

UniShield 360 brings these jobs into one web platform, built on three pillars:

| | Pillar | What it does |
| :---: | --- | --- |
| **1** | **Gender-mixing monitoring** | Where campus policy separates male and female students, cameras detect a man and a woman staying close to each other (5 m by default), including walking together, and capture evidence that shows both people. |
| **2** | **Uniform compliance, men only** | The dress code is checked for men only: a **white shirt with grey or black trousers** is compliant; anything else is flagged. Women are never evaluated for uniform. |
| **3** | **Enterprise-grade attendance** | Courses, timetables and enrollment, face-recognition attendance from classroom cameras, and an eligibility engine that tracks every student against the exam threshold (75% by default). |

Administrators and security officers watch every camera from one screen, with detections drawn live and raised as alerts. **Every camera detection is a flag for human review, never an automatic penalty**, and every policy can be tuned or switched off to match the institution's rules. The full product definition is in [docs/product.md](docs/product.md).

### Built for institutions

- **Clear lines of authority.** A platform owner above administrators decides who administers each installation. Administrators manage faculty, security officers and students; students see only their own attendance.
- **Accountable by design.** Every sign-in and account change is recorded with who did it, when and from where, and every review decision with the reviewer and the time.
- **Two languages, done properly.** The complete interface in English and Urdu, with a true right-to-left layout and the Nastaliq typeface, chosen per user.
- **Runs on the institution's own servers.** One-command installation with Docker, PostgreSQL and automatic HTTPS. Video and evidence never leave the campus.
- **Smooth live video.** Detection runs on the fastest hardware in the machine, including Intel integrated graphics, and the picture is never more than one frame behind the camera: 30 frames per second with about 20 ms from camera to screen on an ordinary laptop.
- **Honest about accuracy.** The detector is measured on footage it has never seen, with published methods and confidence intervals, not on its own training data.

## Capabilities

| Capability | What it covers | Status |
| --- | --- | --- |
| **Gender-mixing monitoring** | Male/female pairs within the configured distance, both people captured, events sent to the security review queue | 🟡 Detection, tracking and events work on a pixel-distance rule. Metric (5 m) calibration, minimum duration and walking-together detection: Module 13 |
| **Uniform compliance (men only)** | Men out of uniform flagged with snapshot evidence; women never evaluated | 🟡 Works on live video with the three policy classes (v0.9.0). Multi-frame confirmation: Module 14 |
| **Fast inference engine** | ONNX Runtime by default, Intel OpenVINO for Intel GPUs and NPUs, CUDA and DirectML when installed, OpenCV as the fallback; chosen automatically. Newest-frame capture, background evidence writing, and live frame rate, delay and detection time on the monitoring page | 🟢 v0.10.0 ([benchmarks](docs/model-evaluation.md#speed)) |
| **Detector evaluation and retraining** | Leakage-safe test sets, per-class and per-policy accuracy with confidence intervals, reproducible training and export | 🟢 v0.9.0 ([guide](docs/model-evaluation.md)) |
| **Security review** | Review queue with evidence viewer, status and policy filters; confirm, dismiss or reopen with undo; reviewer and time recorded | 🟢 v0.6.0 |
| **Attendance management** | Courses, automatic N-week timetables, theory and lab enrollment, per-session marking | 🟢 Manual marking. Corrections and locking: Modules 21–23 |
| **Exam eligibility** | Attendance percentage per course and component, with eligible, at-risk and not-eligible bands | 🟢 Working. Counting rules refined in Module 24 |
| **Face-recognition attendance** | Consent-based enrollment, automatic attendance from classroom cameras, instructor review of uncertain matches | ⚪ Modules 18–20 |
| **Authentication and roles** | Argon2id passwords, rotating refresh tokens in HttpOnly cookies, CSRF and brute-force protection; Owner, Administrator, Faculty, Security and Student permissions on every endpoint ([details](docs/authentication.md)) | 🟢 v0.4.0 |
| **Access governance** | Owner-only administrator rights, access log of every sign-in and account change, signed-in devices with remote sign-out, per-user activity | 🟢 v0.7.0 |
| **English and Urdu** | Interface and API messages in both languages; right-to-left layout, Nastaliq typeface, local dates and numbers; language kept per account ([details](docs/i18n.md)) | 🟢 v0.8.0 |
| **Real-time alerts** | Authenticated WebSocket push, on-screen and audible alerts | ⚪ Module 16 |
| **Control room** | Live multi-camera grid with overlays, alert feed, full-screen camera view | ⚪ Module 17 (single live camera works today) |
| **Web app** | Role-aware dashboard, live monitoring, review queue, attendance workspace, directories, account settings; light and dark themes; built for desktop browsers ([frontend](frontend/README.md)) | 🟢 v0.6.0 |
| **Deployment** | Signed multi-architecture images on GitHub Packages; Compose stack with PostgreSQL and an HTTPS reverse proxy ([guide](docs/deployment.md)) | 🟢 v0.5.0 |

🟢 available · 🟡 working, being completed · ⚪ planned

### Who uses it

| Role | Sees and does |
| --- | --- |
| **Platform owner** | Everything; grants and withdraws administrator access for each installation |
| **Administrator** | Everything in the installation except owner and administrator accounts |
| **Security officer** | Live cameras, alerts and the review queue |
| **Faculty** | Their courses: attendance and eligibility |
| **Student** | Their own attendance and eligibility, nothing else |

## Screenshots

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

## How it works

```mermaid
flowchart LR
    subgraph Cameras["Cameras"]
        CAM["Webcam · IP camera (RTSP) · video file"]
    end

    subgraph Backend["Backend · FastAPI"]
        CAP["Capture thread<br/>newest frame only"]
        DET["Detector<br/>YOLOv8n · ONNX Runtime / OpenVINO<br/>3 policy classes"]
        TRK["Tracker"]
        POL["Policy rules<br/>gender mixing · uniform (men)"]
        API["REST API<br/>roles · audit · attendance · eligibility"]
        STREAM["Live stream"]
        CAP --> DET --> TRK --> POL
    end

    subgraph Storage["Storage"]
        DB[(PostgreSQL)]
        EV[[Evidence snapshots]]
    end

    subgraph Web["Web app · Next.js"]
        UI["Dashboard · live monitoring · review queue<br/>attendance · directories · access log"]
    end

    CAM --> CAP
    POL -->|events for review| DB
    POL --> EV
    POL --> STREAM
    API <--> DB
    UI <-->|HTTPS · JSON| API
    UI <-->|video| STREAM
```

1. A capture thread reads the camera continuously and keeps only the newest frame, so slow processing never builds a backlog of old video.
2. Each frame is letterboxed exactly as in training and passed to the detector, running on the fastest engine available (an Intel GPU through OpenVINO, ONNX Runtime on the CPU, or CUDA/DirectML), which finds people and gives each one a **policy role**: man in uniform, man not in uniform, or woman.
3. A tracker follows each person from frame to frame.
4. Policy rules raise an event when a man and a woman are close together, or when a man is not in uniform. Repeated events for the same people are suppressed for a cooldown period.
5. Each event is stored in the background, with a snapshot and the detector's confidence, and appears in the **review queue**, where a security officer confirms or dismisses it.

The current and target designs are described in [docs/architecture.md](docs/architecture.md).

### Technology

| Layer | Technologies |
| --- | --- |
| Web app | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, Lucide icons, Sonner |
| API | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, PyJWT, Argon2 |
| Computer vision | Custom-trained YOLOv8n exported to ONNX; ONNX Runtime, Intel OpenVINO (optional) and OpenCV inference engines; class roles read from model metadata |
| Model tooling | `unishield_ml`: evaluation, leakage-safe datasets, Ultralytics training and export, benchmarks |
| Data | PostgreSQL 17 (SQLite for development), Alembic migrations |
| Delivery | Docker (multi-architecture, signed provenance), Docker Compose, Caddy (automatic HTTPS), GitHub Actions, CodeQL, Dependabot |

## Get started

### Option A · Docker (recommended)

Runs the web app, API, PostgreSQL and a reverse proxy with one command. Requires Docker with Compose v2.

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
cp .env.example .env          # set UNISHIELD_SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d
docker compose exec backend python -m app.db create-owner --email you@example.com --name "Your Name"
```

Open **<http://localhost:8080>**. For a demonstration with sample data, run `docker compose exec backend python -m app.db seed` instead. Production setup (HTTPS, IP cameras, backups, upgrades) is described in the [deployment guide](docs/deployment.md).

### Option B · From source (development, laptop webcam)

**Prerequisites:** Python 3.12+ (developed on 3.13), Node.js 20+ and npm. A webcam is optional; set `UNISHIELD_CAMERA_ENABLED=false` to run without one.

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
python scripts/download_weights.py        # fetches and verifies the detection model
```

**API:**

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pip install -e ".[openvino]"             # optional: Intel graphics/NPU acceleration (fastest on Intel laptops)
python -m app.db seed                    # optional: synthetic demo data (no real students)
uvicorn app.main:app --reload            # http://localhost:8000 · interactive API docs at /docs
```

**Web app** (in a second terminal):

```bash
cd frontend
npm install
npm run dev                              # http://localhost:3000
```

Open the web app on `localhost` (not `127.0.0.1`), so it talks to the API on the same host name, which the session cookies require.

**Accounts.** Sign in with a demo account (password `UniShield-Demo-2026`), or create real ones. The platform owner decides who is an administrator; administrators manage everyone else.

```bash
python -m app.db create-owner --email you@example.com --name "Your Name"          # platform owner
python -m app.db create-admin --email it@university.edu --name "IT Office"        # administrator
```

| Demo account | Role |
| --- | --- |
| `owner@example.edu` | Platform owner |
| `admin@example.edu` | Administrator |
| `security@example.edu` | Security officer |
| `faculty@example.edu` | Faculty |
| `student@example.edu` | Student |

The database schema is created and migrated automatically on start-up. Configuration is read from `UNISHIELD_*` environment variables or `backend/.env`; every option is listed in [backend/.env.example](backend/.env.example). Health checks are served at `/health/live` and `/health/ready`.

## The detection model

UniShield uses a **custom YOLOv8n detector** trained on a project-specific dataset with Ultralytics, exported to ONNX (12.3 MB). It runs on the fastest inference engine the server has: Intel OpenVINO on Intel graphics or NPUs, ONNX Runtime on the CPU (or CUDA and DirectML GPUs), and OpenCV as the fallback.

| Policy role | Meaning | Used by |
| --- | --- | --- |
| `male_compliant` | Man in the uniform: white shirt with grey or black trousers | Gender mixing |
| `male_violation` | Man not in the uniform | Gender mixing, uniform compliance |
| `female` | Woman; never evaluated for uniform | Gender mixing |

The backend reads the class names stored in the model file and maps them to these roles **by name**, so a retrained model works without code changes; classes without a role are ignored. The shipped model also carries four leftover classes from an earlier dataset, which the detector never scores.

**Accuracy.** The training run reported mAP50 0.995. With the Ultralytics formula that is the score of a *perfect* detector, reached from the first epoch, which points to near-duplicate video frames in both training and validation data. Those numbers are therefore not a measure of real-world accuracy. UniShield ships the tools to measure it properly: clip-level splits, leakage checks, and evaluation on footage the model has never seen, reporting per-class precision and recall with 95% confidence intervals, gender accuracy and uniform accuracy. Results on a campus test set will be published in the [model card](ml/README.md).

**Speed.** Measured with `python -m unishield_ml benchmark --compare` on a laptop with a 13th-generation Intel Core i5-1334U (640 × 480 frames, total detection time per frame):

| Engine and device | Per frame | Frames per second |
| --- | ---: | ---: |
| OpenVINO · Intel Iris Xe graphics (FP32) | 16.4 ms | 61 |
| ONNX Runtime · CPU | 36.5 ms | 27 |
| OpenCV 5 · CPU (fallback) | 40.0 ms | 25 |
| OpenCV 4 · CPU (v0.9.0) | 70.9 ms | 14 |

With OpenVINO installed, the live pipeline keeps up with a 30 fps camera, about 20 ms from camera to screen, with no dropped frames.

See the [model card](ml/README.md) and the [model evaluation and data guide](docs/model-evaluation.md).

## Documentation

| Guide | Contents |
| --- | --- |
| [Product definition](docs/product.md) | Policies, roles, performance targets, licensing notes |
| [Deployment](docs/deployment.md) | Docker images, Compose, HTTPS, cameras, backups and upgrades |
| [Architecture](docs/architecture.md) | Current design and the v1.0 target |
| [Authentication](docs/authentication.md) | Roles and permissions, tokens, CSRF, brute-force protection |
| [Languages](docs/i18n.md) | English and Urdu, right-to-left layout, translating text |
| [Database](docs/database.md) | Schema, integrity rules, migrations, demo data |
| [Model card](ml/README.md) | Detector, classes, training configuration, limitations |
| [Model evaluation and data guide](docs/model-evaluation.md) | Test clips, labelling, evaluation reports, retraining, speed |
| [Roadmap](docs/roadmap.md) | The module plan and release conventions |
| [Project audit](docs/project-audit.md) | The technical audit that started the rebuild, and its issue register |
| [Changelog](CHANGELOG.md) | Every release |

### Repository layout

```text
unishield-360/
├── backend/        FastAPI service: API, database, authentication, computer-vision pipeline
├── frontend/       Next.js web application (English and Urdu)
├── ml/             Model tooling (unishield_ml), training recipe, model card; weights downloaded
├── deploy/         Reverse-proxy configuration (Caddy)
├── scripts/        Weight download and dependency locking
├── docs/           Product, deployment, architecture, security, languages, database, model evaluation
├── .github/        CI, CodeQL, Docker publishing, Dependabot, issue and pull-request templates
├── compose.yaml    The complete stack: proxy, web app, API, PostgreSQL
└── .env.example    Settings for the Compose stack
```

## Roadmap

UniShield 360 is delivered in **30 modules across six phases**. Every module is a tagged release (`v0.N.0`); Module 30 ships **v1.0.0**.

| Phase | Modules | Focus | Status |
| --- | --- | --- | --- |
| 1 · Foundation | 1–6 | Repository, backend architecture, database and migrations, authentication, CI/CD and Docker, design system | ✅ Complete |
| 2 · Platform | 7–8 | Platform owner and access governance, English and Urdu | ✅ Complete |
| 3 · Vision control room | 9–17 | Class taxonomy and evaluation, ONNX Runtime, tracking, camera workers, gender-mixing and uniform engines, evidence, real-time alerts, control room | 🔄 In progress (Modules 9–10 ✅) |
| 4 · Face attendance | 18–20 | Consent-based enrollment, recognition engine, automated attendance with review | ⏳ |
| 5 · Academic core | 21–25 | Semesters and timetables, people and enrollment, attendance marking, eligibility, reports and student portal | ⏳ |
| 6 · Ship | 26–30 | Analytics, data governance, end-to-end testing, hardening, v1.0.0 | ⏳ |

The module-by-module plan is in [docs/roadmap.md](docs/roadmap.md).

## Responsible use

UniShield 360 processes images of people, and some of its features involve sensitive judgements. It is built on these principles:

- **Flags, not verdicts.** Computer-vision output never triggers automatic action against a person. Every event goes to a human reviewer, who can dismiss it.
- **Configurable policies.** Each monitoring policy can be tuned or switched off to match the institution's rules.
- **Measured accuracy.** The detector is evaluated on footage it has never seen, and the method and its limits are published.
- **Consent for biometrics.** Face recognition (Modules 18–20) will require explicit enrollment consent, encrypted storage of templates and a manual fallback.
- **Data minimisation.** Evidence and biometric data stay on the institution's servers and will follow configurable retention limits (Module 15 and Module 27).
- **Institutional approval.** Each deployment must be approved by the institution and comply with local privacy and data-protection law.

## Contributing and security

Issues and suggestions are welcome; please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md) first. To report a vulnerability privately, follow [SECURITY.md](SECURITY.md).

## Licensing

The source code is released under the **GNU Affero General Public License v3.0** ([LICENSE](LICENSE)). The detection model was trained with [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics), which is also AGPL-3.0.

Institutions that need a commercial licence, installation support or a supported deployment can contact the author through [GitHub](https://github.com/muhammadtaimoorajmal). Licensing considerations for commercial distribution are summarised in [docs/product.md](docs/product.md#licensing-notes-for-commercial-sale).

<div align="center">
<sub>UniShield 360 · designed and built by <a href="https://github.com/muhammadtaimoorajmal">Muhammad Taimoor Ajmal</a></sub>
</div>
