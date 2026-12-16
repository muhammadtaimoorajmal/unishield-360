<div align="center">

<img src="docs/images/hero.svg" alt="UniShield 360: campus compliance, monitoring and attendance. A live camera tile shows a man and a woman walking together, each recognised and boxed, with the distance between them measured." width="100%"/>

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
[![YOLOX](https://img.shields.io/badge/YOLOX-person%20detection-00A0E9)](docs/models.md)
[![SigLIP](https://img.shields.io/badge/SigLIP-gender%20%26%20uniform-4285F4)](docs/models.md)
[![ONNX](https://img.shields.io/badge/ONNX%20Runtime%20%C2%B7%20OpenVINO-005CED?logo=onnx&logoColor=white)](docs/models.md#speed)

[Why UniShield](#why-unishield-360) ·
[Capabilities](#capabilities) ·
[Screenshots](#screenshots) ·
[How it works](#how-it-works) ·
[Get started](#get-started) ·
[Models](#the-perception-models) ·
[Documentation](#documentation) ·
[Roadmap](#roadmap) ·
[Licensing](#licensing)

</div>

---

> [!NOTE]
> **Pre-release, version 0.15.** The platform core (accounts and roles, access governance, English and Urdu, the review queue, attendance and eligibility, containerised deployment), live gender-mixing and uniform detection on any camera, management of any number of cameras, per-camera zones and calibration, detection rules edited in the web app with a live preview, and an evidence pipeline with short clips, merged repeats and automatic retention work today. Real-time alerts, the control room and face attendance are being completed module by module towards **v1.0**. Every capability's status is stated in the [table below](#capabilities) and in the [roadmap](docs/roadmap.md).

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
- **Smooth live video.** Detection runs on the fastest hardware in the machine, including Intel integrated graphics, and recognising each person happens beside the video, never in its way: 27 frames per second with about 55 ms from camera to screen on an ordinary laptop, with every person checked.
- **Works on any camera, honestly measured.** Pretrained, openly licensed models need no training on the institution's footage. On 46 hand-labelled clips, including phone video from a Pakistani campus, 76 of 80 checks passed: no false gender-mixing event, and every man out of uniform caught. A built-in scenario runner lets each institution repeat the test on its own cameras.

## Capabilities

| Capability | What it covers | Status |
| --- | --- | --- |
| **Gender-mixing monitoring** | A man and a woman within 5 m for at least 1 second, including walking together (recognised from shared movement); one event per pair, with the snapshot and a close-up of each person, sent to the security review queue | 🟢 v0.11.0, distance in metres from the lens and body height; per-camera distance, calibration and zones in v0.13.0 |
| **Uniform compliance (men only)** | Men not in a white shirt with grey or black trousers flagged with snapshot evidence, after several looks agree; women never evaluated; the uniform is described in words and can be changed without retraining | 🟢 v0.11.0; edited in the web app with a live preview in v0.14.0 |
| **Detection rules** | Administrators describe the men's uniform in plain words, choose relaxed, balanced or strict judging, switch each rule on or off for every camera and set the mixing minimum time; **Try it on a camera** shows how an unsaved wording judges the people in view; changes reach every running camera within a second and are recorded in the access log | 🟢 v0.14.0 |
| **Evidence pipeline** | Each event keeps a snapshot, a close-up of every person and a short clip of the seconds before and after it, played in the review queue; repeats of the same people are merged into one event ("Seen 5×") instead of filling the queue; evidence is deleted automatically after a configurable number of days (sooner for dismissed events), while the event and its review stay on record; clips pause when the disk is nearly full | 🟢 v0.15.0 |
| **Perception engine** | YOLOX person detection, ByteTrack tracking, SigLIP gender and uniform recognition on a background thread; any camera, portrait or landscape, up to 4K ([models](docs/models.md)) | 🟢 v0.11.0 |
| **Camera management** | Webcams, network cameras (RTSP/HTTP) and video files added, edited and switched on or off in the web app; one pipeline per camera with shared models, automatic reconnection, live state and frame rate per camera; stream passwords never shown or logged | 🟢 v0.12.0 |
| **Zones and site calibration** | Watch and ignore zones drawn on each camera's picture (a public road, a reception desk or a poster is never checked); rules, mixing distance and a distance correction per camera, applied live without a restart | 🟢 v0.13.0 |
| **Scenario testing** | Play labelled clips through the live pipeline and score every expected event; JSON reports and event snapshots ([guide](docs/scenario-testing.md)) | 🟢 v0.11.0 |
| **Fast inference engine** | ONNX Runtime by default, Intel OpenVINO for Intel GPUs and NPUs, CUDA and DirectML when installed, OpenCV as the fallback; chosen automatically. Newest-frame capture, background evidence writing, and live frame rate, delay and detection time on the monitoring page | 🟢 v0.10.0 ([benchmarks](docs/model-evaluation.md#speed)) |
| **Custom detector tooling** | For institutions that train their own policy-class detector: leakage-safe test sets, per-class accuracy with confidence intervals, reproducible training and export | 🟢 v0.9.0 ([guide](docs/model-evaluation.md)) |
| **Security review** | Review queue with evidence viewer, event clips, close-ups of the people involved, repeat counts, status and policy filters; confirm, dismiss or reopen with undo; reviewer and time recorded; event descriptions in English and Urdu | 🟢 v0.6.0, close-ups and translated descriptions in v0.13.0, clips and repeat counts in v0.15.0 |
| **Attendance management** | Courses, automatic N-week timetables, theory and lab enrollment, per-session marking | 🟢 Manual marking. Corrections and locking: Modules 21–23 |
| **Exam eligibility** | Attendance percentage per course and component, with eligible, at-risk and not-eligible bands | 🟢 Working. Counting rules refined in Module 24 |
| **Face-recognition attendance** | Consent-based enrollment, automatic attendance from classroom cameras, instructor review of uncertain matches | ⚪ Modules 18–20 |
| **Authentication and roles** | Argon2id passwords, rotating refresh tokens in HttpOnly cookies, CSRF and brute-force protection; Owner, Administrator, Faculty, Security and Student permissions on every endpoint ([details](docs/authentication.md)) | 🟢 v0.4.0 |
| **Access governance** | Owner-only administrator rights, access log of every sign-in and account change, signed-in devices with remote sign-out, per-user activity | 🟢 v0.7.0 |
| **English and Urdu** | Interface and API messages in both languages; right-to-left layout, Nastaliq typeface, local dates and numbers; language kept per account ([details](docs/i18n.md)) | 🟢 v0.8.0 |
| **Real-time alerts** | Authenticated WebSocket push, on-screen and audible alerts | ⚪ Module 16 |
| **Control room** | Live multi-camera grid with overlays, alert feed, full-screen camera view | ⚪ Module 17 (each camera can be watched on the monitoring page today) |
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

<p align="center">
  <img src="docs/images/how-it-works.svg" alt="Animated illustration: a man and a woman walk through a camera view, are detected, tracked and recognised, the distance between them is measured, and a mixing event with both close-ups reaches the review queue. A lone man without the uniform is flagged the same way." width="100%"/>
</p>

Under the hood, each camera runs this pipeline:

```mermaid
flowchart LR
    subgraph Cameras["Cameras"]
        CAM["Webcam · IP camera (RTSP) · video file"]
    end

    subgraph Backend["Backend · FastAPI"]
        CAP["Capture thread<br/>newest frame only"]
        DET["Person detector<br/>YOLOX · ONNX Runtime / OpenVINO"]
        TRK["ByteTrack<br/>one id per person"]
        REC["Recognition thread<br/>SigLIP · gender · uniform"]
        POL["Policy rules<br/>gender mixing (5 m) · uniform (men)"]
        API["REST API<br/>roles · audit · attendance · eligibility"]
        STREAM["Live stream"]
        CAP --> DET --> TRK --> POL
        TRK --> REC --> POL
    end

    subgraph Storage["Storage"]
        DB[(PostgreSQL)]
        EV[[Evidence<br/>snapshots · close-ups · clips]]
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

1. Each camera has its own capture thread, which reads it continuously and keeps only the newest frame, so slow processing never builds a backlog of old video and one camera never holds up another.
2. The frame is scaled to the processing size without changing its shape, and **YOLOX** finds every person in it, on the fastest engine available (an Intel GPU through OpenVINO, ONNX Runtime on the CPU, or CUDA/DirectML).
3. **ByteTrack** follows each person from frame to frame with a stable id, even through short occlusions.
4. A background thread crops each person from the full-resolution frame and asks **SigLIP** whether they look like a man or a woman and, for men, whether they wear the uniform. Each person's last eight looks are combined, so one bad frame never flips a decision, and the video never waits.
5. Policy rules raise an event when a man and a woman stay within 5 m of each other for a second (distance estimated in metres from the lens and the people's height in the picture), or when a man is not in uniform. An event about the same people as a recent one is counted on that event instead of raising a new one, even when a person's track was briefly lost.
6. Each event is stored in the background, with a snapshot, a close-up of each person and a few seconds of video from before and after it, and appears in the **review queue**, where a security officer confirms or dismisses it. Evidence is deleted automatically once the institution's retention period has passed.

The current and target designs are described in [docs/architecture.md](docs/architecture.md).

### Technology

| Layer | Technologies |
| --- | --- |
| Web app | Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, Lucide icons, Sonner |
| API | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, PyJWT, Argon2 |
| Computer vision | YOLOX person detection, ByteTrack (own implementation), SigLIP zero-shot recognition; ONNX Runtime, Intel OpenVINO (optional) and OpenCV inference engines; optional custom YOLOv8n detector |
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

**Prerequisites:** Python 3.12+ (developed on 3.13), Node.js 20+ and npm. The laptop webcam is registered as the first camera on first start; more cameras are added on the monitoring page. Set `UNISHIELD_CAMERA_ENABLED=false` to run without opening any camera.

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
python scripts/download_models.py         # fetches and verifies the models (about 300 MB)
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

## The perception models

UniShield uses pretrained, openly licensed models, so it works on any campus camera without collecting and labelling footage first:

| Job | Model | Licence |
| --- | --- | --- |
| Find people | [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX)-tiny (nano and s also available) | Apache-2.0 |
| Follow each person | ByteTrack, implemented in UniShield | AGPL-3.0 (this project) |
| Man or woman; uniform or not | [SigLIP](https://huggingface.co/google/siglip-base-patch16-224), compared with written descriptions | Apache-2.0 |

Because the uniform is described in words (`white shirt`, `black trousers`, `grey trousers`), an institution with a different uniform changes two settings instead of retraining a model.

**Accuracy.** Measured with the [scenario runner](docs/scenario-testing.md) on 46 hand-labelled clips: 27 public stock clips of people walking and 19 phone clips from a Pakistani university campus (classrooms, corridors, events):

| Check | Result |
| --- | ---: |
| A man and a woman together: mixing raised | 10 of 12 |
| No man and woman together: no mixing raised | 32 of 32 |
| A man not in uniform: uniform event raised | 28 of 28 |
| A man in uniform: nothing raised | 6 of 8 |

That is 76 of 80 checks, with the same result on an Intel GPU and on a plain CPU. The misses were a woman seen from behind in a long coat, a crowded group photo, and two men in uniform seated behind desks. The test set shows where the pipeline works and where it fails; it is not a precise error rate, so each institution should run the scenario runner on its own cameras. Limits are listed in the [model guide](docs/models.md#limitations).

**Speed.** On a laptop with an Intel Core i5-1334U:

| Path | Person detection | Recognition per person (background) | Live video |
| --- | ---: | ---: | ---: |
| Intel Iris Xe graphics (OpenVINO) | 13.9 ms | 36–41 ms | 27 fps, 55 ms camera to screen |
| CPU (ONNX Runtime) | 21.7 ms | about 77 ms | 19 fps in Docker, 79 ms |

A custom YOLOv8n detector trained on policy classes is still supported (`UNISHIELD_DETECTOR=custom`) for institutions that train their own; the [evaluation guide](docs/model-evaluation.md) covers that path. The model shipped with earlier versions scored 0 of 31 on the stock clips where the perception engine scored 31 of 31, which is why the default changed.

## Documentation

| Guide | Contents |
| --- | --- |
| [Product definition](docs/product.md) | Policies, roles, performance targets, licensing notes |
| [Deployment](docs/deployment.md) | Docker images, Compose, HTTPS, cameras, backups and upgrades |
| [Architecture](docs/architecture.md) | Current design and the v1.0 target |
| [Authentication](docs/authentication.md) | Roles and permissions, tokens, CSRF, brute-force protection |
| [Languages](docs/i18n.md) | English and Urdu, right-to-left layout, translating text |
| [Database](docs/database.md) | Schema, integrity rules, migrations, demo data |
| [Models](docs/models.md) | Perception stack, downloads, speed, accuracy, limitations, changing the uniform |
| [Scenario testing](docs/scenario-testing.md) | Checking UniShield on your own footage |
| [Custom model card](ml/README.md) | The optional custom detector: classes, training configuration, limitations |
| [Custom model evaluation](docs/model-evaluation.md) | Test clips, labelling, evaluation reports and retraining for the custom detector |
| [Roadmap](docs/roadmap.md) | The module plan and release conventions |
| [Project audit](docs/project-audit.md) | The technical audit that started the rebuild, and its issue register |
| [Changelog](CHANGELOG.md) | Every release |

### Repository layout

```text
unishield-360/
├── backend/        FastAPI service: API, database, authentication, computer-vision pipeline
├── frontend/       Next.js web application (English and Urdu)
├── ml/             Custom-detector tooling (unishield_ml), training recipe, model card
├── deploy/         Reverse-proxy configuration (Caddy)
├── scripts/        Model download and dependency locking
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
| 3 · Vision control room | 9–17 | Class taxonomy and evaluation, inference engines, perception engine, camera workers, gender-mixing and uniform engines, evidence, real-time alerts, control room | 🔄 In progress (Modules 9–15 ✅) |
| 4 · Face attendance | 18–20 | Consent-based enrollment, recognition engine, automated attendance with review | ⏳ |
| 5 · Academic core | 21–25 | Semesters and timetables, people and enrollment, attendance marking, eligibility, reports and student portal | ⏳ |
| 6 · Ship | 26–30 | Analytics, data governance, end-to-end testing, hardening, v1.0.0 | ⏳ |

The module-by-module plan is in [docs/roadmap.md](docs/roadmap.md).

## Responsible use

UniShield 360 processes images of people, and some of its features involve sensitive judgements. It is built on these principles:

- **Flags, not verdicts.** Computer-vision output never triggers automatic action against a person. Every event goes to a human reviewer, who can dismiss it.
- **Configurable policies.** Each monitoring policy can be tuned or switched off to match the institution's rules.
- **Measured accuracy.** The models are evaluated on footage they have never seen, the method and its limits are published, and institutions can repeat the test on their own cameras.
- **Appearance, not identity.** Gender is inferred from how a person looks and can be wrong, which is one more reason every event goes to a reviewer ([limitations](docs/models.md#limitations)).
- **Consent for biometrics.** Face recognition (Modules 18–20) will require explicit enrollment consent, encrypted storage of templates and a manual fallback.
- **Data minimisation.** Evidence and biometric data stay on the institution's servers. Evidence is deleted automatically after a retention period the institution sets (dismissed events sooner); biometric data will follow the same rule (Module 27).
- **Institutional approval.** Each deployment must be approved by the institution and comply with local privacy and data-protection law.

## Contributing and security

Issues and suggestions are welcome; please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md) first. To report a vulnerability privately, follow [SECURITY.md](SECURITY.md).

## Licensing

The source code is released under the **GNU Affero General Public License v3.0** ([LICENSE](LICENSE)). The default models, YOLOX and SigLIP, are Apache-2.0 and are downloaded from their publishers; the optional custom detector was trained with [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics) (AGPL-3.0). Third-party notices are in [docs/models.md](docs/models.md#third-party-notices).

Institutions that need a commercial licence, installation support or a supported deployment can contact the author through [GitHub](https://github.com/muhammadtaimoorajmal). Licensing considerations for commercial distribution are summarised in [docs/product.md](docs/product.md#licensing-notes-for-commercial-sale).

<div align="center">
<sub>UniShield 360 · designed and built by <a href="https://github.com/muhammadtaimoorajmal">Muhammad Taimoor Ajmal</a></sub>
</div>
