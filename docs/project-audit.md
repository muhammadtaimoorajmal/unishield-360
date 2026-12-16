# Project Audit — December 2026

This is a technical audit of the UniShield 360 prototype, carried out on 2026-12-14 before the rebuild began. Every finding was checked against the source code, the database schema, the checkpoint metadata or a runtime check of the model. Each issue is mapped to the roadmap module that resolves it.

> File paths refer to the prototype layout. In Module 1 the weights moved to `ml/weights/` and the dead scripts were removed; in Module 2 the backend was restructured into the `backend/app/` package; in Module 3 the database gained migrations and constraints. The register in §8 records which findings have been resolved since.

## 1. Summary

The prototype consists of two independent subsystems:

1. **A working manual attendance system.** It covers course creation with automatic timetable generation, theory/lab enrollment, per-session marking and an eligibility calculation. It is the most complete part of the project.
2. **A single-camera computer-vision demo.** A custom YOLOv8n model (ONNX, run through OpenCV DNN) feeds a centroid tracker and a pixel-distance proximity rule. Violations are logged to SQLite with snapshots and shown in a review page.

These subsystems do not exchange data, and several advertised capabilities do not exist yet: face-recognition attendance, ByteTrack, DeepFace, real-time WebSocket alerts and authentication.

## 2. Verified state of the advertised features

| Feature (as previously advertised) | Actual implementation |
| --- | --- |
| YOLOv8 detection via Ultralytics | Custom YOLOv8n exported to ONNX and run with `cv2.dnn`. Ultralytics is not used at runtime |
| ByteTrack tracking | Greedy nearest-centroid tracker |
| Crops fed to uniform/gender classifiers | No crops or classifiers. The detector's class decides everything. An earlier HSV colour classifier was deleted |
| DeepFace face-recognition attendance | Not implemented. Attendance is marked manually; the `face_encoding` column is never used |
| WebSocket real-time alerts | Echo placeholder. The frontend polls every 5 seconds |
| 75% exam-eligibility threshold | Bands: below 65% "Not Eligible", 65–75% "At Risk", 75% and above "Eligible" |
| Admin review | Confirm/dismiss works; reviewed items reappear in the UI on the next poll |

## 3. Model and training

- The checkpoint and the ONNX metadata both declare **7 classes**: `Civilian`, `Formal`, `Org Shirt`, `Uniform`, `Male_Compliant`, `Male_Violation`, `Female`. A runtime check confirmed the ONNX output shape `(1, 11, 8400)`.
- Training ran on Google Colab (run 17, fine-tuned from run 16): 50 epochs, batch 16, 640 px, optimizer `auto` (AdamW). The dataset YAML, images, labels and training notebook are not in the repository.
- Reported validation metrics are near-perfect from epoch 1 onwards, and recall is identical in every epoch. This suggests validation leakage or an overly easy validation set. Real-world accuracy is **unknown**. See the [model card](../ml/README.md).

## 4. Computer vision pipeline

**Critical class-mapping defect.** `person_detector.py` assumes three classes (`0 Female`, `1 Male_Compliant`, `2 Male_Violation`) and maps every class ID above 2 to 0. Against the real 7-class model, this gives:

| Model class | Treated as | Consequence |
| --- | --- | --- |
| 0 Civilian | Female, compliant | Mislabelled |
| 1 Formal | Male, compliant | Mislabelled |
| 2 Org Shirt | Male, **violation logged** | False uniform violations |
| 3 Uniform · 4 Male_Compliant · 5 Male_Violation · 6 Female | Female | Real violations are never logged |

As a result, every uniform and proximity event the prototype produces is unreliable.

**Class decoding defect (found in Module 2, A-22).** The table above describes what the code *intended*. In practice it was worse: the detector took the class index from `cv2.minMaxLoc(scores)[3][0]`. For a one-dimensional score row, `minMaxLoc` returns the location as `(0, index)`, so element `[0]` was always 0. Every detection was therefore decoded as class 0 and labelled `Female`, and neither uniform nor proximity events could ever be produced. This matches the empty `violations` table in the development database. Fixed in v0.2.0 by reading element `[1]`; a unit test now covers it.

Further pipeline findings:

- Proximity is the centre-to-centre **pixel** distance (under 150 px) between boxes. There is no calibration, depth, duration or zone logic, so the rule cannot tell physical closeness or interaction apart from overlap in the image.
- Boxes are stretched 45% upwards and NMS is class-agnostic. Labels can change from frame to frame because there is no smoothing.
- Snapshot filenames use the format `%Y%md_%H%M%S`, which drops the day of the month. Snapshots from different days of the same month can overwrite each other.
- Confidence values stored with violations are hard-coded (0.95 / 0.85) rather than taken from the model (fixed in v0.9.0, A-13).
- The camera is opened when `main.py` is imported, and there is no reconnection logic. The MJPEG generator busy-loops for every viewer.

## 5. Backend

- No authentication or authorisation on any endpoint. CORS allows every origin, with credentials (restricted to configured origins in Module 2).
- `POST /api/v1/users` always fails: the schema includes `enrollment_type`, which is not a column on `User`.
- Editing a course deletes and regenerates every session and attendance record for that course, so attendance already marked is lost.
- Eligibility treats unmarked records in completed sessions, `leave`, and any unrecognised status as *present*. The attendance status is not validated.
- "Submit & lock" is enforced only in the frontend; the API still accepts changes.
- Sessions are created with `instructor_id=1` hard-coded, and user 1 is a student. (Module 3: generated sessions no longer get an instructor, the migration clears references to non-faculty users, and the API only accepts faculty or admin instructors.)
- Database, model and snapshot paths are relative to the working directory, and there is no configuration via environment variables.
- Database enums are not enforced (plain string columns), and there are no uniqueness constraints on enrollments or attendance records. SQLite foreign keys are not enabled, so deletes leave orphans behind: the development database held 80 attendance records for sessions that no longer exist. (Fixed in Module 3.)
- `seed_data.py` referenced columns that no longer exist, and there were no migrations apart from a one-off `ALTER TABLE` script.

## 6. Frontend

- Next.js 16 / React 19. Tailwind utility classes are used throughout the markup, but Tailwind is not installed, so those classes have no effect.
- The dashboard figures are hard-coded and the alert list is always empty. The Students and Admin pages are placeholders.
- The violations type filter does nothing, and timestamps stored as naive UTC are shown as local time.
- The API base URL is hard-coded to `http://127.0.0.1:8000`. There is no authentication UI.
- The attendance module is fully wired to the API. It is the strongest part of the frontend.

## 7. Security, privacy and fairness

- Inferring gender from appearance and enforcing a "mixing" policy is a sensitive use of computer vision. Errors fall unevenly across clothing styles, body types, skin tones and lighting conditions. Model output must only ever produce flags for human review.
- The live camera stream and evidence snapshots are reachable without authentication. *(Fixed in Module 4: admin and security roles only.)*
- The development database contains personal data (student names and roll numbers). It is excluded from version control.
- Planned biometric features need explicit consent, encrypted template storage, retention limits and a non-biometric alternative.
- Violation reviews record no reviewer identity or reason, so there is no audit trail. *(Module 4 records the reviewer and time; Module 7 adds an audit trail of sign-ins and account changes; review reasons and review history arrive in Module 17.)*

## 8. Issue register

| ID | Severity | Issue | Resolved in |
| --- | --- | --- | --- |
| A-01 | Critical | 3-class assumption against a 7-class model | ✅ Module 9: classes resolved by name from the model's metadata; only the three policy classes (`Male_Compliant`, `Male_Violation`, `Female`) are scored, the four leftover classes are ignored |
| A-02 | Critical | Course edit wipes attendance | Module 21 |
| A-03 | Critical | Eligibility counts unmarked/invalid statuses as present | 🟡 Module 2: invalid statuses rejected; counting rules fixed in Modules 23–24 |
| A-04 | Critical | No authentication / authorisation | ✅ Module 4 |
| A-05 | High | Snapshot filename collisions | ✅ Module 2 |
| A-06 | High | `POST /users` always fails | ✅ Module 2 |
| A-07 | High | Unverified training metrics / possible leakage | ✅ Module 11: confirmed on real footage. The custom model scored 0 of 31 scenario checks (A-26); the default detector was replaced by pretrained models that score 31 of 31. The evaluation tools from Module 9 remain for custom models |
| A-08 | High | Dataset and training configuration missing from repository | 🟡 Module 9: reproducible training recipe and `train` / `export` commands. The original run-17 dataset stays off-repository (personal data) |
| A-09 | High | Camera opened at import time, no reconnection, MJPEG busy loop | ✅ Module 2; several cameras managed in the web app, Module 12 |
| A-10 | High | Reviewed violations reappear; filter does nothing | ✅ Module 6: the API filters by status and policy, and the review queue shows pending, confirmed and dismissed events separately |
| A-11 | Medium | Working-directory-dependent paths, no configuration | ✅ Module 2 |
| A-12 | Medium | No migrations; enums and uniqueness not enforced | ✅ Module 3 |
| A-13 | Medium | Hard-coded confidence values | ✅ Module 9: events store the detection's confidence (the weaker of the two people for gender mixing) |
| A-14 | Medium | Pixel-only proximity rule | 🟡 Module 11: distance estimated in metres from the lens's field of view and each person's height, with a minimum duration. Per-camera floor calibration in Module 13 |
| A-15 | Medium | Tailwind classes without Tailwind; static dashboard | ✅ Module 6: Tailwind CSS 4 design system; the dashboard shows live events, today's counts and system health (analytics in Module 26) |
| A-16 | Medium | Server-side session lock missing | Module 23 |
| A-17 | Low | Naive UTC timestamps shown as local time | 🟡 Module 3: API returns explicit UTC (`…Z`); frontend display in Module 6 |
| A-18 | Low | Duplicate code (static mount, `get_db`, schemas) | ✅ Module 2 |
| A-19 | Low | Unpinned dependencies; unused packages | ✅ Module 5: hash-locked backend dependencies (`backend/requirements.lock`), npm lock file enforced with `npm ci`, Dependabot |
| A-20 | Low | Unused third-party weights and dead scripts | ✅ Module 1 |
| A-21 | Low | ESLint: 14 errors (11 × `no-explicit-any`, 2 × `no-unescaped-entities`, 1 × `set-state-in-effect`); TypeScript compiles cleanly | ✅ Module 5: zero errors and warnings, enforced in CI |
| A-22 | Critical | Class index read from the wrong `minMaxLoc` coordinate: every detection decoded as class 0, no events ever logged | ✅ Module 2 |
| A-23 | High | Inference pre-processing differed from training: frames were padded at the top-left with black, while Ultralytics trains on centred letterboxes padded with grey (114) | ✅ Module 9: identical letterbox, verified by unit tests |
| A-24 | High | Live video could fall behind the camera: capture, detection, encoding and evidence writing ran one after another on one thread, so a slow step (or an IP camera's buffer) delayed the picture and nothing measured it | ✅ Module 10: newest-frame capture thread, stale frames skipped and counted, evidence written in the background, frame rate and delay measured and shown |
| A-25 | Low | The monitoring page's overlay legend showed colours and a grey "policy not applied" class that the video no longer draws | ✅ Module 10: legend matches the overlay colours, including the gender-mixing line |
| A-26 | Critical | On 19 real-world clips the custom detector's three policy classes never fired (highest score 0.00); it emitted only the four leftover garment classes and missed people entirely in several clips, so no gender-mixing or uniform event could ever be raised outside its training footage | ✅ Module 11: pretrained person detector (YOLOX) and zero-shot gender and uniform recognition (SigLIP); 31 of 31 scenario checks. The custom model remains available as `UNISHIELD_DETECTOR=custom` |
| A-27 | High | Frames were resized to the processing size without keeping their shape, so portrait and 4K video was squashed before detection | ✅ Module 11: frames are scaled to fit, keeping their aspect ratio |
| A-28 | Medium | A video file used as the camera could play a burst of frames after a slow step, because the playback clock caught up by up to a second at once | ✅ Module 11: playback catches up by at most one frame |
| A-29 | High | On local campus footage, men in the correct uniform were flagged when only part of them was visible: people cut off by the edge of the frame, or too small for their trousers to be seen | ✅ v0.11.1: no uniform verdict for people touching the frame edge or under 240 pixels tall; the uniform needs three clear views of the outfit |
| A-30 | High | A person whose gender was ambiguous (a woman walking away in a checked shirt) could be decided after two looks that barely leaned one way, and then raise a uniform event | ✅ v0.11.1: gender needs three looks, a clear average margin and three in four looks agreeing; ambiguous people stay undecided |
| A-31 | High | A camera error inside the capture thread (for example running out of memory while decoding a 4K frame) ended the thread silently: the camera kept reporting live with frozen figures and never recovered | ✅ v0.11.1: read errors count as failed reads and the camera reconnects; live figures drop to zero when frames stop |
| A-32 | High | A stream password in the camera source (`rtsp://user:password@…`) was written to the log and to the camera's error message | ✅ v0.11.1: masked as `***` in every log line and message |
| A-33 | Low | The frame rate on the monitoring page spiked after a stall (it averaged instantaneous rates), and a new MJPEG frame was only drawn when the next one arrived | ✅ v0.11.1: frame intervals are averaged; each MJPEG part carries its length |
