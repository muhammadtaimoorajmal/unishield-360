# Product definition

UniShield 360 is a **product for universities**: one platform that enforces campus conduct policies with computer vision and runs enterprise-grade, face-recognition attendance. It is built to be sold to and deployed at many institutions, so every policy, threshold and rule described below is **configurable per institution**. Nothing institution-specific is hard-coded.

This document is the source of truth for *what* the product does. The [roadmap](roadmap.md) describes *when* each part is built, and the [architecture](architecture.md) describes *how*.

## The three pillars

### 1. Gender-mixing policy monitoring

Some universities do not permit male and female students to be together on campus outside approved settings. UniShield 360 monitors camera feeds and flags potential breaches of such a policy for review.

| Rule | Default | Configurable |
| --- | --- | --- |
| A male and a female person are within the policy distance of each other | **5 metres** | Distance, per institution and per camera |
| They stay close for a minimum time, to ignore people simply passing each other | A few seconds | Minimum duration |
| They **walk together** (move in the same direction at a similar pace while close) | Flagged as a higher-severity event | On/off, sensitivity |
| Where and when the rule applies | Everywhere, always | Camera zones (e.g. exclude offices, clinics, family areas) and schedules |

When a breach is detected, the system **captures both people at that moment**: the full frame plus an individual crop of each person. It then creates one event with the evidence, the camera, the time, the measured distance and how long the breach lasted.

**Measuring metres.** A single camera sees pixels, not metres. A real-world distance needs **per-camera calibration**: an installer marks a few points of known distance on the floor once, and the system computes a ground-plane mapping. Without calibration, the system falls back to an estimate based on a person's apparent height in the image and the lens's field of view, and shows the distance as approximate. (Since v0.11.0 the estimate is in place, with a 1-second minimum duration; floor calibration and zones follow in Module 13.)

### 2. Uniform policy (male students)

| Rule | Default |
| --- | --- |
| Applies to | **Male students only.** Female students are never checked against the uniform policy |
| Compliant uniform | **White shirt** with **grey or black trousers** |
| Anything else | Uniform violation |

Since v0.11.0, people are found by a pretrained person detector (YOLOX) and each tracked person is compared with written descriptions by an image-text model (SigLIP): *a man* or *a woman*, and the uniform (*white shirt*, *grey trousers*, *black trousers*) against other outfits. Because the uniform is described in words, an institution with a different uniform changes a setting instead of retraining a model. A violation is only raised after several looks at the same tracked person agree, not from a single frame. See [models.md](models.md). This avoids false alarms from motion blur, occlusion or someone turning around.

### 3. Attendance and exam eligibility

Attendance is the enterprise core of the product. Its quality bar is that of enterprise ERP software such as SAP Fiori applications: clean, consistent, role-based screens, and reliable data with a full audit trail.

- **Face-recognition attendance.** Classroom cameras recognise enrolled students during a class session and mark them present automatically. Low-confidence matches go to the instructor for one-click confirmation.
- **Consent-based face enrollment** with quality checks; face templates are encrypted at rest.
- **Manual and bulk marking** remain available for every session, and every change is audited (who, when, old value, new value).
- **Academic structure:** semesters, courses, theory/lab components, timetables, enrollments and sessions.
- **Exam eligibility:** the attendance threshold (75% by default) is computed per course and per component, with clear *Eligible*, *At Risk* and *Not Eligible* states, early warnings and explainable numbers.
- **Self-service and reports:** students see their own attendance and eligibility; staff export PDF/Excel reports.

## Roles

| Role | Typical user | Can |
| --- | --- | --- |
| Platform owner | The product's developer and licensor, or the person a customer appoints | Everything an administrator can, plus granting and withdrawing administrator and owner access. Owner and administrator accounts can only be changed by an owner |
| Administrator | IT / registrar office | Everything else, including users (faculty, security officers, students), institution settings and policies |
| Security officer | Campus discipline or security staff | Watch live cameras, review and resolve policy events, view evidence |
| Faculty | Instructors | Manage the sessions and attendance of their courses, review face-recognition matches |
| Student | Students | View their own attendance, eligibility and profile, and nothing else |

**Access control is audited.** Every sign-in, sign-out, password change, account creation, role change, deactivation and password reset is recorded with who did it, to whom, when and from which IP address. Owners and administrators see the full access log; every user sees the activity on their own account and can sign out any of their devices remotely.

**Creating the first owner.** The owner account is created on the server with `python -m app.db create-owner --email <address> --name "<name>"` (inside Docker: `docker compose exec backend python -m app.db create-owner ...`). The same command promotes an existing account. The owner then grants administrator access to the people each customer institution appoints, and can withdraw it at any time.

## Web application

- **Desktop web first.** UniShield 360 is a browser application for desktop and laptop screens: control rooms, offices and staff workstations. Phone layouts stay usable, but native mobile apps are out of scope before v1.0.0.
- **Two languages: English and Urdu.** English is the default for international customers; Urdu, with right-to-left layout, serves institutions in Pakistan. No other languages are planned. Each user chooses their language.
- **Control room.** An administrator or security officer watches every connected camera from one screen, with detections drawn live and gender-mixing and uniform events raised as alerts. Development and demonstrations use a laptop webcam; IP cameras (RTSP) are added through configuration, without code changes.

## Live video performance

Live monitoring must be smooth and fast:

- Video capture, inference and streaming run in separate stages, so a slow step never freezes the video. Each stage works on the most recent frame and drops stale frames instead of building a backlog.
- Inference runs on the fastest engine in the machine: Intel OpenVINO on Intel graphics and NPUs, ONNX Runtime on the CPU or on CUDA/DirectML GPUs, with OpenCV as the fallback, plus vectorised post-processing. (Since v0.11.0, an ordinary Intel laptop runs the full pipeline, with every person recognised, at 27 fps and about 55 ms from camera to screen.)
- Multi-object tracking (ByteTrack) keeps identities stable between frames, so heavy models do not need to run on every frame: recognition looks at each person a few times on a background thread and the decision is kept with the track.
- Frames per second, latency and dropped frames are measured and shown, and are covered by benchmarks.

## Selling to many universities

- **One deployment per institution**, on-premises or in the institution's cloud. CCTV footage and biometric data stay inside the university, which is usually a legal requirement.
- **Institution settings:** name, logo and colours, academic calendar, attendance threshold, and every policy parameter above, all editable in the admin UI.
- **Policies can be switched off.** A university without a gender-mixing rule disables that pillar completely.
- **Docker-based installation** with a documented upgrade path. Database migrations run automatically, with backups.

## Principles that protect the product

These principles are part of the product, not optional extras. They are what make it acceptable to a university's legal team and defensible when a decision is challenged.

- **Flags, not verdicts.** The system never disciplines anyone automatically. Every uniform or proximity event is reviewed by an authorised person, who can dismiss it. Every review is recorded.
- **Explainable evidence.** Each event shows what was detected, where, when, with what confidence and for how long.
- **Least privilege.** Live video and evidence are visible only to authorised roles.
- **Retention limits.** Evidence is deleted automatically after a period the institution sets (90 days by default, 7 days after an event is dismissed); the event and its review stay on record. Biometric data will follow the same rule.
- **Consent and fallback** for face recognition, with manual attendance always available.

## Licensing notes for commercial sale

These points need a decision before the product is sold. The technical work is planned in the roadmap.

| Component | License | Implication |
| --- | --- | --- |
| UniShield 360 source code | AGPL-3.0 (copyright: the author) | As the copyright holder, the author can sell the product under a separate commercial license (dual licensing). Third parties who use the public AGPL code must publish their changes |
| Default models: YOLOX (Megvii) and SigLIP (Google) | Apache-2.0 | Commercial use, including closed-source distribution, is allowed with attribution and the licence text. Since v0.11.0 these are the default, so the product no longer depends on an AGPL model |
| Optional custom detector trained with Ultralytics YOLOv8 | AGPL-3.0 (Ultralytics) | Only used with `UNISHIELD_DETECTOR=custom`. Closed-source distribution of a YOLOv8-trained model requires an **Ultralytics Enterprise License**; leave it out of closed-source builds |
| Face detection and recognition models | Varies | Many popular face-recognition models are licensed for *non-commercial use only*. Modules 18–19 will use only models whose licenses allow commercial use |
