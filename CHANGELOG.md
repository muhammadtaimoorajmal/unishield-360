# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Each `0.N.0` release corresponds to roadmap module *N* (see [`docs/roadmap.md`](docs/roadmap.md)).

## [Unreleased]

## [0.15.0] — 2026-12-16 · Module 15: Evidence pipeline

Each event now comes with a short clip, repeats of the same people no longer fill the review queue, and evidence is deleted automatically when the institution's retention period has passed.

### Added

- **Event clips.** Every new event keeps about seven seconds of the annotated video (three before it, four after), written in the background as a WebM file of about 0.5 MB and played in the review queue next to the snapshot. Recording reuses the frames already encoded for the live stream, so it costs the video nothing: live video stayed at 23 frames per second on a laptop CPU while clips were written. `clip_url` on each event; `/api/v1/media` serves clips with range requests so the player can seek.
- **Repeats merged into one event.** An event about the same people within the merge window (5 minutes by default) is counted on the earlier event, shown as *Seen 5×* with the time it was last seen, instead of a new card. Two sightings are the same person when they share a track, or when the earlier person left the view no more than 20 seconds ago and the two look alike (SigLIP appearance similarity of at least 0.96). People in view at the same time are never merged: on local footage, different people side by side reached a similarity of 0.97, so appearance alone is not trusted. A repeat of an event already reviewed starts a new event. On a looping campus clip, two men out of uniform produced two events seen 19 and 13 times, instead of 32 cards.
- **Evidence retention.** Evidence of pending and confirmed events is deleted 90 days after they were last seen, and of dismissed events 7 days after the decision (both configurable). A background clean-up runs a minute after start-up, then every hour, and at once when the retention is shortened. The event and its review stay on record, marked *Evidence deleted*, so statistics stay complete. Files UniShield wrote that no event refers to are removed after a day; nothing outside the evidence folder, and no file UniShield did not name, is ever deleted.
- **Evidence card on the Detection rules page**: clips on or off, the merge window, both retention periods, the disk space evidence takes and has left, and the latest clean-up. Changes are recorded in the access log. English and Urdu.
- Migration `0009`: `clip_path`, `occurrences`, `last_seen_at` and `evidence_deleted_at` on events; the evidence settings on `site_policies`. New settings `UNISHIELD_EVIDENCE_CLIPS`, `UNISHIELD_EVENT_MERGE_MINUTES`, `UNISHIELD_EVIDENCE_RETENTION_DAYS`, `UNISHIELD_DISMISSED_RETENTION_DAYS` (first start), `UNISHIELD_CLIP_PRE_SECONDS`, `UNISHIELD_CLIP_POST_SECONDS`, `UNISHIELD_EVIDENCE_MIN_FREE_MB` and `UNISHIELD_EVIDENCE_SWEEP_MINUTES`.

### Changed

- A man who stays out of uniform in view no longer raises a new event after every cooldown; each repeat is counted on his first event.
- Clips pause while less than 1 GB is free on the evidence disk, and the Detection rules page says so; snapshots go on.
- Media responses carry their exact content type and `X-Content-Type-Options: nosniff`.

### Fixed

- An event whose snapshot could not be written (a full disk, for example) was lost entirely. It is now recorded without the snapshot.
- The *Time together before an event* field on the Detection rules page was not linked to its label for screen readers, and showed no message when out of range.

## [0.14.0] — 2026-12-16 · Module 14: Detection rules in the web app

Administrators now set the rules every camera applies from the web app, describe the men's uniform in their own words, and see how a wording judges the people on a camera before saving it.

### Added

- **Detection rules page** (`/policy`, owners and administrators; *Administration → Detection rules*). Gender mixing and uniform switched on or off for every camera, the seconds a man and a woman must stay close before an event, the uniform's shirt and up to six allowed trousers in plain English, and how strictly it is judged: **relaxed**, **balanced** (the calibrated default) or **strict**. Unsaved changes are held in a sticky bar with Save and Discard, and the built-in uniform can be restored in one click. English and Urdu.
- **Try it on a camera.** Before saving, the page judges the people in a running camera's newest picture with the wording being edited and marks each one on the clean picture: in uniform, not in uniform, too far or cut off, woman or unsure, with the match margin against the threshold. It uses one look per person and touches nothing live (`POST /api/v1/policy/preview`).
- **Live, audited changes** (`GET`/`PATCH /api/v1/policy`, migration `0008`, table `site_policies`). A saved change reaches every running camera within a frame, without a restart. A new wording is encoded before it is saved, so a wording the server cannot use is refused with a clear message and recognition never stops; uniform looks taken under the old wording are discarded while gender decisions are kept. Every change is recorded in the access log as *Detection rules changed*, with each rule before and after.
- The monitoring page's *Active policies* card shows the uniform as it is described now, the minimum time together, and rules switched off for the whole site, with an *Edit rules* link for administrators.

### Changed

- **The `UNISHIELD_UNIFORM_*` and `UNISHIELD_MIXING_*` settings only seed the rules on first start**; afterwards the stored rules apply (`UNISHIELD_MIXING_DISTANCE_M` stays the default distance of new cameras).
- **The SigLIP text encoder is loaded on first use**, not at start-up, so it holds no memory until a new wording is used. It is now part of the default model download and of the Docker image, so any wording works out of the box.
- The rule switch used in the camera editor is a shared `Toggle` component.

### Fixed

- When a camera's frames needed neither resizing nor mirroring (a 640×480 source that is not mirrored), overlays were drawn on the camera frame itself, so evidence close-ups and the zone picture could contain labels. Overlays now always go on a copy.
- `python -m app.db create-owner` and `create-admin` accepted email addresses on reserved domains (such as `example.test`) that the sign-in form refuses, creating accounts nobody could sign in to. They now apply the same check.
- `backend/README.md` listed the uniform threshold default as 0.02; it is 0.01. The access-log documentation now lists the camera actions too.

### Documentation

- The README opens with an animated banner and shows the pipeline as an animated illustration (self-contained SVGs with synthetic figures and a reduced-motion fallback).
- New *Detection rules* sections in the backend README and the deployment guide; *Changing the uniform* in the models guide rewritten for the web app; database, architecture, authentication and roadmap updated.

## [0.13.0] — 2026-12-16 · Module 13: Zones and site calibration

Each camera now checks only the part of its picture that matters, with its own rules and calibration, and every event shows a close-up of each person involved.

### Added

- **Zones** (`app/cv/zones.py`). Administrators draw up to 12 **watch** and **ignore** zones on a camera's current picture (Live monitoring → **Zones**). With watch zones, only people standing inside one are checked; people standing in an ignore zone (a public road, a reception desk, a poster) never are. A person stands where their feet are. People outside are drawn as "Not watched" and never sent to the recogniser. `GET /api/v1/cameras/{id}/snapshot` serves the picture zones are drawn on.
- **Rules and calibration per camera** (migration `0007`): gender mixing and uniform switches, the mixing distance (new cameras take `UNISHIELD_MIXING_DISTANCE_M`), and a **distance correction** computed from a measured reference distance. These, the field of view and the zones are applied to the running camera without a restart; a rule switched off in `.env` stays off everywhere.
- **Walking together.** A mixing pair whose two people both moved the same way while close is recognised as walking together, and the event says so.
- **Close-ups of both people.** Every event saves a close-up of each person involved next to its snapshot, cut from the full-resolution frame. The review queue shows them under the snapshot, labelled with the track numbers seen on the live video.
- **Event facts** (`violations.facts`): the rule, distance, duration, walking together and the people involved, stored as data. The dashboard and review queue describe events from them in English or Urdu; older events keep their stored sentence.
- The monitoring page shows the selected camera's rules and watched area, and the overlay legend explains zone outlines. The access log records rule changes and the number of zones.
- A calibration guide in the [deployment guide](docs/deployment.md#calibrating-each-camera).

### Changed

- Changing a camera's field of view no longer restarts it.

## [0.12.0] — 2026-12-16 · Module 12: Camera management

UniShield now watches any number of cameras. Administrators add webcams, network cameras and video files on the monitoring page, and each one runs on its own without restarting the server.

### Added

- **Camera registry** (`cameras` table, migration `0006`). Each camera has a name, an optional location, a short key used on events and evidence (made from the name when not given), a source (webcam number, RTSP/HTTP stream URL or video file), a lens field of view, and mirror and on/off switches.
- **One pipeline per camera** (`app/cv/manager.py`). Every enabled camera has its own capture, processing and evidence threads, so a slow or unreachable camera never holds up the others. The detector and recogniser are loaded once and shared under locks. Adding, editing or switching a camera starts, restarts or stops only that camera; renaming it restarts nothing.
- **Camera API.** `GET`/`POST /api/v1/cameras` and `GET`/`PATCH`/`DELETE /api/v1/cameras/{id}`, plus `GET /api/v1/cameras/{id}/stream` (MJPEG) and `/status` (live performance). Administrators and the owner manage cameras; security officers can view them. Every change is written to the audit log (*Camera added*, *Camera edited*, *Camera removed*).
- **Stream passwords stay on the server.** Passwords in stream URLs, and `password`, `token` or `key` query parameters, are returned and audited as `***`. Sending the masked URL back keeps the stored password, so an address can be edited without retyping it.
- **Live state per camera:** live, connecting, offline (with the reason), stopped or off, with frame rate, delay and people in view.
- **Monitoring page:** a list of every camera with its live state, a click to watch any of them, and an editor for administrators (name, location, source type, field of view, mirror, on/off) with remove and turn-on actions. In English and Urdu.
- The access log describes camera changes field by field.

### Changed

- On first start, when no camera is registered, the camera from `UNISHIELD_CAMERA_ID`, `_SOURCE`, `_MIRROR` and `_HFOV_DEG` is registered (the laptop webcam by default), so new and existing installations keep working. An empty source registers none; the Docker Compose stack now leaves it empty, and cameras are added on the monitoring page.
- `/api/v1/video_feed` and `/api/v1/video_feed/status` follow the default camera (the first one running).
- `/health/ready` summarises every camera, for example "2 of 3 cameras live (offline: hall)", and is `degraded` while some are offline.
- `UNISHIELD_CAMERA_ENABLED=false` keeps every camera closed, while cameras can still be managed.

## [0.11.1] — 2026-12-16 · Calibration on local campus footage

The perception engine was checked on 19 clips filmed on a Pakistani university campus (classrooms, corridors, events) besides 27 public stock clips, all labelled by hand. Mixing was raised in every expected case, and every man out of uniform was caught. The errors found came from men in uniform who were only partly visible, and from people whose gender cannot be told from their appearance. This release fixes both, and makes cameras more robust. Over all 46 clips, 76 of 80 checks pass: no false mixing in 32 clips without it, mixing raised in 10 of 12 couples, and every one of 28 men out of uniform flagged. On the campus footage, men in uniform correctly passed went from 0 of 5 to 3 of 5 with no violation missed ([details](docs/models.md#accuracy)).

### Changed

- **No uniform verdict for people who are only partly visible.** People touching the edge of the frame, or under 240 pixels tall (was 160), are tracked and checked for gender but not judged on uniform, and the uniform needs three clear views of the outfit. These cases caused most false uniform events on campus footage.
- **Gender is decided more carefully.** At least 3 looks (was 2), a clear average margin (0.015) and three in four looks agreeing. A person who looks ambiguous stays undecided instead of being guessed, so a woman seen from behind is no longer flagged for uniform.
- **Local dress.** The uniform is now also compared with a white shalwar kameez, a kurta and a long tunic, so these are not mistaken for a shirt and trousers. The bundled prompt embeddings were regenerated.
- **`UNISHIELD_UNIFORM_THRESHOLD` defaults to 0.01** (was 0.02), the value with the fewest errors on the labelled footage.

### Fixed

- A camera error while reading a frame (for example running out of memory while decoding 4K video) no longer stops the camera for good: the error counts as a failed read and the camera reconnects. The frame rate and head count drop to zero when frames stop, instead of freezing at their last values.
- Stream passwords (`rtsp://user:password@…`, and `password`, `token` or `key` parameters) are masked as `***` in log lines and camera error messages.
- Frame rates on the monitoring page no longer spike after a stall: the time between frames is averaged instead of the instantaneous rate.
- Each MJPEG frame states its length, so browsers draw it as soon as it arrives instead of waiting for the next one.

## [0.11.0] — 2026-12-16 · Module 11: Perception engine

Gender mixing and uniform detection now work on real-world footage from any camera. Tested on 19 real clips of people walking, the custom model shipped until now raised none of the expected events (0 of 31 checks). The new perception engine raises all of them and no false ones (31 of 31), on an Intel GPU and on a plain CPU alike:

- a man and a woman walking together are flagged for gender mixing, and the man is checked for uniform;
- a woman alone raises nothing;
- a man alone is checked for uniform only: a white shirt with grey or black trousers passes, anything else is flagged.

### Added

- **General perception stack** (`UNISHIELD_DETECTOR=general`, the new default), built on pretrained, openly licensed models that need no training on institution footage:
  - **YOLOX person detection** (`app/cv/person_detector.py`; Megvii, Apache-2.0): nano, tiny (default) and s, the official ONNX exports, on every inference engine;
  - **SigLIP recognition** (`app/cv/recognition.py`; Google, Apache-2.0), used zero-shot. Each person is compared with written descriptions: *a man* or *a woman*, and the uniform against other outfits for the whole body, the upper body and the lower body. On Intel GPUs and NPUs it runs the FP16 encoder through OpenVINO, on CPUs the INT8 encoder through ONNX Runtime;
  - **recognition on a background thread** (`RecognitionWorker`). New people are looked at first, then undecided ones, and decided people are re-checked every 2 seconds. The video never waits, and the queue can never fall behind;
  - **multi-look evidence** (`app/cv/evidence.py`). Each person keeps their last 8 looks, and decisions need at least 2, so one bad frame never flips a person's gender or uniform. People too small to judge are not judged: gender needs 96 pixels of height, the uniform 160.
- **The uniform is described in words.** `UNISHIELD_UNIFORM_TOP`, `UNISHIELD_UNIFORM_BOTTOMS` and `UNISHIELD_UNIFORM_THRESHOLD` change the policy without retraining anything. The default descriptions' embeddings ship with the backend (`app/cv/data/prompt_bank.npz`, 120 KB). Other descriptions are encoded at start-up by the optional SigLIP text encoder, tokenised by a dependency-free tokeniser (`app/cv/tokenizer.py`).
- **Gender mixing in metres.** Each person's distance from the camera is estimated from the lens's field of view (`UNISHIELD_CAMERA_HFOV_DEG`, default 70°) and their height in the picture (`UNISHIELD_PERSON_HEIGHT_M`, 1.7 m). A man and a woman within `UNISHIELD_MIXING_DISTANCE_M` (5 m) for `UNISHIELD_MIXING_MIN_SECONDS` (1 s) raise one event per pair, which states the distance and duration. Short misses of up to a second do not reset the timer, so people walking together are followed through a passer-by.
- `UNISHIELD_MIXING_ENABLED` and `UNISHIELD_UNIFORM_ENABLED` switch each policy off, and `UNISHIELD_RECOGNITION_ENABLED`, `UNISHIELD_RECOGNITION_DEVICE` and `UNISHIELD_RECOGNITIONS_PER_FRAME` control recognition.
- **Scenario runner** (`python -m app.cv scenarios FOLDER --manifest FILE`). It plays labelled clips through the live pipeline in video time, scores each expected event, and writes JSON reports and event snapshots. Institutions can use it to check UniShield on their own cameras ([guide](docs/scenario-testing.md)).
- **`scripts/download_models.py`** downloads the models in bundles (`general`, `gpu`, `accurate`, `text`, `custom`, `custom-training`) from their publishers, at pinned versions, with SHA-256 verification. `scripts/download_weights.py` remains as a wrapper for the custom model.
- The monitoring page shows the detector and recogniser in use, the recognition time per person and the number of people in view. The legend shows each person's status colour: man in uniform, man not in uniform, woman, checking. All in English and Urdu.
- `GET /api/v1/video_feed/status` reports `detector`, `recognizer`, `recognition` (`recogniser`, `detector` or `off`), `recognition_ms` and `people`.
- New guides: [models](docs/models.md), with the stack, speed, accuracy, limitations and third-party notices, and [scenario testing](docs/scenario-testing.md).

### Changed

- **Tracking is ByteTrack** (`app/cv/tracker.py`): a Kalman filter per person and two-stage association that uses low-score detections to keep people through partial occlusion. It replaces the centroid tracker.
- **Frames keep their shape.** Frames are scaled to fit the processing size instead of being stretched to it, so portrait phones and 4K cameras are no longer squashed (audit A-27). Recognition crops come from the full-resolution frame.
- Video labels show each person's status (*Checking*, *Woman*, *Man · uniform*, *Man · no uniform*). A filled tag on the line between a man and a woman gives their distance.
- Event details are written in plain words, for example "Man (track 3) and woman (track 4) within 2.1 m for 1 s".
- The custom policy-class detector remains available as `UNISHIELD_DETECTOR=custom`. Its classes now feed the same evidence windows, so it also needs two agreeing frames.
- `/health/ready` names any missing model file and the command that downloads it. The API keeps running without models.
- The Docker image contains the `general` and `custom` model bundles. CI caches the models.
- The default models are Apache-2.0, so the product no longer depends on an AGPL-licensed model for closed-source distribution ([licensing notes](docs/product.md#licensing-notes-for-commercial-sale)).

### Removed

- `UNISHIELD_PROXIMITY_THRESHOLD_PX`. The gender-mixing distance is now set in metres.

### Fixed

- A video file used as the camera could play a burst of frames after a slow step. Playback now catches up by at most one frame (audit A-28).

### Performance

On a laptop with an Intel Core i5-1334U:

| | Intel Iris Xe (OpenVINO) | CPU (ONNX Runtime) |
| --- | ---: | ---: |
| YOLOX-tiny person detection | 13.9 ms | 21.7 ms |
| SigLIP, per person look (background) | 36–41 ms | about 77 ms |
| Live pipeline, every person recognised | 27 fps, 55 ms camera to screen | 19 fps, 79 ms (Docker) |

## [0.10.0] — 2026-12-15 · Module 10: Inference engine

### Added

- **Inference engines** (`app/cv/inference.py`). The detection model now runs on the fastest engine that works on the machine:
  - **ONNX Runtime**, the new default, with full graph optimisation. It uses CUDA, DirectML or CoreML when the installed build provides them, and the CPU otherwise;
  - **Intel OpenVINO**, an optional extra (`pip install -e ".[openvino]"`) that runs the model on Intel integrated or discrete graphics and NPUs;
  - **OpenCV DNN**, kept as the fallback of last resort.

  `auto` prefers OpenVINO on an Intel GPU or NPU, then ONNX Runtime, then OpenCV. A configured engine or device that cannot start falls back to the automatic choice with a warning, so a wrong setting never switches detection off.
- Settings `UNISHIELD_INFERENCE_ENGINE`, `UNISHIELD_INFERENCE_DEVICE`, `UNISHIELD_INFERENCE_THREADS` and `UNISHIELD_INFERENCE_PRECISION` (OpenVINO GPU precision: exact FP32 by default, FP16 opt-in), and `UNISHIELD_STREAM_JPEG_QUALITY` for the live stream.
- `GET /api/v1/video_feed/status` (administrators and security officers): published and captured frame rates, detection time, delay from camera to screen, skipped frames and the engine in use.
- **Live performance on the monitoring page**, in English and Urdu: frame rate, delay on screen, detection time, engine and device, and skipped frames, refreshed every 2 seconds. The frame rate also appears next to the camera's *Live* badge.
- `python -m unishield_ml benchmark --compare` measures every engine and device available on the machine side by side. `benchmark`, `evaluate` and `prelabel` accept `--engine`, `--device`, `--threads` and `--precision`. Evaluation reports name the engine they ran on, and benchmarks show the processor's model name. CI publishes the comparison for its runners.
- A video file used as the camera source plays at its own frame rate and loops, for demonstrations without a camera.

### Changed

- **Live video stays current.** The video pipeline now runs three threads:
  - a capture thread reads the camera continuously and keeps only the newest frame;
  - a processing thread always analyses that newest frame;
  - an evidence thread writes snapshots and database rows in the background.

  When analysis is slower than the camera, old frames are skipped and counted instead of queued, so the picture is never more than one processing step behind (audit A-24). Live cameras are asked for a one-frame driver buffer, and local webcams for the processing resolution.
- The detector runs the model once at start-up. This warm-up makes the first camera frame as fast as the rest, and reports a model whose output does not match its class names before the first frame instead of on it.
- `/health/ready` names the engine and device, and reports the camera's delay as well as its frame rate.
- The monitoring page's overlay legend now matches what the video draws: green for a man in uniform or a woman, red for a man not in uniform, and the red line between a man and a woman who are close together (audit A-25).
- The video card on the monitoring page no longer stretches to the height of the side panel.

### Performance

Measured on a laptop with an Intel Core i5-1334U (640 × 480 frames, total detection time per frame):

| Engine and device | v0.9.0 | v0.10.0 |
| --- | ---: | ---: |
| OpenCV · CPU | 70.9 ms (14 fps) | 40.0 ms (25 fps), with OpenCV 5.1 |
| ONNX Runtime · CPU (default) | — | 36.5 ms (27 fps) |
| OpenVINO · Iris Xe graphics, FP32 | — | 16.4 ms (61 fps) |
| OpenVINO · Iris Xe graphics, FP16 | — | 12.1 ms (82 fps) |

End to end, the live pipeline on that laptop runs at the camera's full 30 frames per second, with about 20 ms from camera to screen and no skipped frames.

### Dependencies

- Added `onnxruntime` 1.32 (core) and an optional `openvino` extra.
- The locked backend image now uses OpenCV 5.1 and SQLAlchemy 2.1, which the version ranges already allowed. The full test suite passes on both.

## [0.9.0] — 2026-12-15 · Module 9: Class taxonomy & honest evaluation

### Added

- **Classes resolved by name, from the model itself.** The backend reads the class names that Ultralytics embeds in the ONNX file (`app/cv/model_info.py`, a small protocol-buffer reader with no new dependency) and maps them to the three policy roles: `male_compliant` (man in the uniform: white shirt, grey or black trousers), `male_violation` and `female` (`app/cv/taxonomy.py`). Several spellings are accepted. A retrained model with a different class order or only these three classes works without code changes.
- **`ml/` tooling** (`python -m unishield_ml`), which runs the backend's own detector so it measures what the product runs:
  - `info` shows a model's classes and their roles;
  - `capture` and `extract` collect frames from cameras or clips, skipping blurred frames and near-duplicates;
  - `prelabel` drafts labels for a person to correct in Label Studio, CVAT or Roboflow;
  - `split` splits by source clip, so frames of one clip never land in both training and test data;
  - `check` validates labels and finds clips or near-identical images shared between splits;
  - `evaluate` reports per-class precision, recall (with 95% confidence intervals), mAP50 and mAP50-95, gender accuracy, men's uniform accuracy, a confusion matrix, and images of every mistake;
  - `train` and `export` retrain from a reproducible recipe (`ml/configs/yolov8n-policy.yaml`), refuse leaked datasets, and verify that the exported model has all three roles;
  - `benchmark` times every stage of detection.
- `docs/model-evaluation.md`: the evaluation workflow, what clips to record, a labelling guide, how to read a report, retraining (including Google Colab), and privacy and consent rules.
- `UNISHIELD_DETECTION_HEAD_EXPANSION` (default `0.45`) makes the overlay's upward box extension configurable.
- A CI job runs the ML tests and publishes the detector's speed on the CI runner.

### Changed

- **Only the three policy classes are scored.** Each box takes the best-scoring *policy* class; the four leftover classes of the shipped model (`Civilian`, `Formal`, `Org Shirt`, `Uniform`) can no longer produce detections or events (audit A-01).
- **Pre-processing now matches training exactly:** a centred letterbox padded with grey (114), as Ultralytics uses. Frames used to be padded at the top-left with black (audit A-23).
- **Faster decoding.** The per-row Python loop (6.7 ms a frame) is replaced by vectorised NumPy (0.3 ms). The detector records per-stage timings, and the health check's model line shows the classes and milliseconds per frame.
- **Events store the real detection confidence** instead of a fixed 0.95: the person's score for uniform events, and the weaker of the two people's scores for gender-mixing events (audit A-13).
- Live overlay: track number, role in words (`MALE - UNIFORM OK`, `MALE - NO UNIFORM`, `FEMALE`) and confidence; captions stay inside the frame.
- Event descriptions name the track and the situation, e.g. "Male (track 2) and female (track 1) close together".
- The model card explains why the reported training scores are not a measure of real accuracy: with Ultralytics' integration a perfect detector scores mAP50 0.995, which is exactly what run 17 reported.

### Removed

- `ml/tools/collect_frames.py`, replaced by `python -m unishield_ml capture` (which runs without a display) and `extract`.
- `app/cv/classes.py`, replaced by `app/cv/taxonomy.py`.

### Measured

- Detector speed on the development laptop (Intel 13th-generation mobile CPU, OpenCV 4.14 DNN): 70.9 ms per 640 × 480 frame, about 14 frames per second; the network takes 68.1 ms of it. Module 10 moves inference to ONNX Runtime.
- Accuracy on new campus footage is not yet measured: it needs a labelled test set, which the new tooling produces.
- The training workflow was verified with Ultralytics 8.4.239: a short run on a synthetic three-class dataset exported an ONNX model (opset 18) that the backend loaded and evaluated without code changes.

## [0.8.0] — 2026-12-15 · Module 8: English and Urdu

### Added

- **The whole web app in Urdu**, alongside English: every page, dialog, toast, empty state, accessible label and browser-tab title. Urdu is laid out right to left and set in the Nastaliq typeface (Noto Nastaliq Urdu, downloaded only when Urdu is on screen); Latin text such as names and emails stays in Geist. Dates, times, relative times and numbers are formatted for the language (`ur-PK`).
- **A language for each account** (`users.locale`, migration `0005`). It is applied on every device the user signs in on. The switch is in the user menu, on **My account → Language** (students included) and on the sign-in page. A choice made before signing in, or an Urdu browser preference on a first visit, is kept and saved to the account at sign-in.
- **API error messages in Urdu.** The API answers in the language of the `Accept-Language` header, which the web app sends with every request: authentication, permission, not-found, conflict and validation messages, password-policy problems and the generic server error. Response shapes and error codes do not change; logs stay in English. The catalogue is `app/core/i18n.py`.
- `PATCH /api/v1/auth/me` accepts `locale` (`en` or `ur`) for every role.
- Attendance summaries carry `course_name` and `component` (`theory`, `lab` or `null`) so clients can label a course part in their own language; `instructor` is `null` when none is assigned (it used to be the text "TBD").
- `docs/i18n.md`: how the language is chosen, right-to-left layout rules, and how to add or translate text. Urdu screenshots in the README.

### Changed

- **Type-checked message catalogues** (`frontend/src/i18n`), English and Urdu side by side in one namespace file per area. A key missing in either language is a type error, and ESLint (`react/jsx-no-literals`) rejects literal text in JSX, so an untranslated string cannot be merged.
- Layouts use logical properties (`ms-*`, `pe-*`, `start-*`, `text-end`, `border-e`) and directional icons flip in Urdu; segmented controls follow the reading direction with the arrow keys. Toasts appear in the inline-end corner.
- A pre-paint script sets `lang` and `dir` before the first frame; an Urdu page stays hidden until it is translated, so English never flashes and the layout never jumps.
- The system-status popover and the dashboard's health card show the translated status followed by the server's technical detail.
- A new backend test fails if an error message written in the code has no Urdu translation, or if the catalogue keeps a message the code no longer uses.

### Removed

- The unused `ThemeToggle` component.

### Known limitations

- Event descriptions written by the current detection prototype (for example "Male_Violation detected") are stored as English text. The gender-mixing and uniform engines (Modules 13–15) will store structured event details that the interface can translate.

## [0.7.0] — 2026-12-15 · Module 7: Platform owner & access governance

### Added

- **Platform-owner role** (`owner`) above administrators. Only an owner can create, change, deactivate or reset the password of administrator and owner accounts, and only an owner can grant or withdraw the administrator and owner roles. Administrators keep managing faculty, security officers and students. The rules live in one place (`app/services/access.py`) and are enforced on every request.
- `python -m app.db create-owner --email … --name …` creates the first owner or promotes an existing account; it is also the recovery path for a locked-out owner. The demo seed adds `owner@example.edu`.
- **Audit trail** (`audit_events` table, migration `0004`): sign-ins and sign-outs, password changes and resets, account creation and edits (with old and new values), role changes, deactivation and reactivation, profile changes and remote sign-outs. Each event keeps who acted, on whose account, both names as they were at the time, the IP address and the time. Secrets are never recorded.
- `GET /api/v1/audit` for owners and administrators, filtered by action and person, newest first.
- **Signed-in devices:** `GET /api/v1/auth/sessions` lists the browsers where an account is signed in; `DELETE /api/v1/auth/sessions/{id}` signs out one of them and `POST /api/v1/auth/sessions/revoke-others` all but the current one.
- `PATCH /api/v1/auth/me` lets staff change their display name (student records stay with the institution) and `GET /api/v1/auth/activity` returns the recent events on the caller's own account.
- Web app, **Users & access**:
  - An **Access log** tab with action and person filters, readable descriptions of each change and paging.
  - Administrator and owner accounts are locked ("Owner only") for administrators, and the role list offers only the roles the signed-in user may give.
  - The "Administrators" tab groups owners and administrators.
- Web app, **My account**: inline display-name editing, a **Signed-in devices** card (browser and operating system, IP address, sign-in and last-activity times; sign out one device or all others) and a **Recent activity** card.
- Documentation: owner rules, the audit trail and signed-in devices in `docs/authentication.md`; `docs/product.md` now records the owner's authority, the two supported languages (English and Urdu) and the desktop-first web application; `docs/database.md` covers the authentication and audit tables.

### Changed

- **Roadmap revised.** The vision control room (gender-mixing and uniform engines, multi-camera workers, real-time alerts, live control-room screen) moves ahead of the academic core and becomes Modules 9–17. Module 8 is internationalisation (English and Urdu, right-to-left). Face-recognition attendance is Modules 18–20 and the academic core Modules 21–25. Module references across the code and documentation follow the new numbering.
- The web app is described and tested as a desktop application; the phone screenshot in the README was replaced by the access log and the account page.
- Administrators can now edit the non-access details of their own account (name, department and so on); changing their own role or deactivating themselves is still refused.
- The user editor only sends the role when it changes, so saving your own account never trips the "cannot change your own role" rule.

## [0.6.1] — 2026-12-15 · Release images

### Fixed

- The v0.6.0 release did not publish a web-app image: building it for arm64 under QEMU emulation stalled on the new Next.js/Turbopack and Tailwind toolchain. Container images are now built natively on amd64 and arm64 runners and merged into one multi-architecture image, and `edge` images from `main` are multi-architecture too. No application changes.

## [0.6.0] — 2026-12-15 · Module 6: Frontend redesign

### Added

- **Design system** built on Tailwind CSS v4, through Next.js 16's native Turbopack loader (`@tailwindcss/turbopack`). Semantic colour tokens (OKLCH) for surfaces, text, status colours and each policy type, with shadows, animations and the Geist typefaces. Motion is reduced when the operating system asks for it.
- **Light and dark themes**, plus a "System" option that follows the operating system. The choice is saved in the browser and applied before the first paint, so pages never flash the wrong theme.
- **Component library** (`src/components/ui/`): buttons, cards, badges, form fields with accessible labels and errors, native modal dialogs with a promise-based confirmation, segmented controls with keyboard navigation, popovers and menus, stat cards, progress rings and bars, skeletons, empty and error states, and toast notifications.
- **Application shell**: a sidebar grouped into Monitoring, Academics and Administration that shows only what the signed-in role may open. It collapses on desktop (remembered per browser) and becomes a drawer on phones. The Review queue badge shows the pending-event count, and a system-status indicator (administrators and security officers) reports the camera, model and database.
- **Role-aware dashboard**:
  - Monitoring roles see today's gender-mixing and uniform alerts, the events awaiting review, the latest events with evidence thumbnails, and system health.
  - Faculty see their courses.
  - Students see their attendance and exam eligibility in each course.
- **Review queue**: evidence cards filtered by status (awaiting review, confirmed, dismissed) and by policy, a full-size evidence viewer, and confirm, dismiss and reopen, each with an undo.
- **Live monitoring**: the camera feed with automatic reconnection, full-screen view, pipeline status, the active policies and the overlay legend.
- **Attendance workspace**:
  - Course directory; create and edit courses, including the weekly timetable.
  - Sessions grouped by week, with a class register (present/absent, "mark remaining present", submit and unlock).
  - Roster management.
  - Exam-eligibility table with band filters, theory/lab split and search.
  - Deep links to a course (`/attendance?course=ID`).
- **Students directory** with search, a gender filter and a per-course attendance summary.
- **Users & access** (administrators): role tabs, search, and creating and editing accounts. An administrator cannot deactivate or demote their own account.
- **My account**: profile, theme, and password change.
- Branded sign-in page, "not found" page and error page.
- API: `GET /api/v1/violations` filters by `status` and `type`, and `GET /api/v1/violations/summary?since=` returns counts by policy and status for the dashboard.

### Changed

- Next.js 16.5 and React 19.3.
- The old per-page CSS modules and the hard-coded inline styles are gone; every page uses the design system.
- When a session expires the app returns to the sign-in page and then back to the page the user was on. A signed-out visitor no longer triggers failed session requests.
- Backend dependency ranges allow OpenCV 5 and SQLAlchemy 2.1 (both tested in CI).
- Dependabot skips TypeScript 7 and ESLint 10 until the Next.js 16 lint toolchain supports them.

### Fixed

- Tailwind utility classes used by the old pages had no effect, because Tailwind was never installed (A-15).
- Password hints in the web app now match the server's policy (at least 10 characters).
- `docker compose up` no longer creates a new anonymous volume each time: the backend's `/data` directory is now the named volume `backend-data`.

### Security

- Resolved every open code-scanning alert:
  - The failed sign-in log line strips line breaks from the client-supplied email address and IP, so a crafted value cannot forge log entries.
  - `python -m app.db seed` no longer prints the demo password; it points to the README instead.
  - Every GitHub Action is pinned to a full commit SHA (with its release in a comment); Dependabot keeps the pins current.

## [0.5.0] — 2026-12-15 · Module 5: Quality gates, CI/CD & Docker

### Added

- **Continuous integration** (`.github/workflows/ci.yml`) on every push and pull request:
  - Backend: Ruff lint and format check, `alembic check`, and the full test suite with coverage, on Python 3.13 with the locked dependencies against SQLite and PostgreSQL 17, and on Python 3.12 with the newest allowed dependencies.
  - Frontend: type-check, ESLint with zero warnings allowed, and a production build.
  - Validation of the Compose file.
- **Container images** for the API and the web app, published to the GitHub Container Registry by `.github/workflows/docker.yml`:
  - `edge` from `main`; `X.Y.Z`, `X.Y` and `latest` from release tags (`linux/amd64` and `linux/arm64`).
  - An SBOM, build provenance and a signed attestation for every pushed image.
  - Both images run as unprivileged users and include health checks. The API image bundles the checksum-verified detector model.
- **One-command deployment** (`compose.yaml`): a Caddy reverse proxy serving the web app and the API on one origin (with automatic HTTPS when given a domain name), the web app, the API and PostgreSQL 17, with persistent volumes. Only the proxy publishes ports. Configured through `.env` (see `.env.example`).
- [`docs/deployment.md`](docs/deployment.md): quick start, production (HTTPS, version pinning), IP cameras, backups and restore, configuration reference.
- **CodeQL** security analysis of the Python, TypeScript and workflow code on every push and weekly.
- **Dependabot**: weekly grouped updates for pip, npm, GitHub Actions, Docker base images and Compose images.
- **Hash-locked backend dependencies** (`backend/requirements.lock`, 37 packages), resolved on Linux by `scripts/lock_backend.py`.
- `UNISHIELD_TEST_DATABASE_URL` runs the API test suite against PostgreSQL; all 231 tests pass on both databases.
- `npm run typecheck`; README badges for CI, CodeQL and the image build.

### Changed

- The web app builds as a Next.js standalone server, without the `X-Powered-By` header.
- Health-probe requests are logged at DEBUG level, so container health checks do not flood the access log.
- `npm run lint` fails on any warning.

### Fixed

- All 14 ESLint errors in the web app (A-21): the attendance page uses real types instead of `any`, and the violations page polls without cascading renders.

## [0.4.0] — 2026-12-15 · Module 4: Authentication & roles

### Added

- **Sign-in** with email and password (`POST /api/v1/auth/login`). Passwords are hashed with Argon2id and upgraded automatically when the hashing parameters change. Password policy: 10–128 characters, at least four different characters, must not contain the user's name or email.
- **Tokens**: 15-minute JWT access tokens and 7-day refresh tokens. Refresh tokens are stored only as SHA-256 hashes, rotated on every use (`POST /api/v1/auth/refresh`), and a reused token revokes its whole session family. `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` and `POST /api/v1/auth/change-password` (signs out every session).
- **Browser sessions in HttpOnly cookies** (access, refresh scoped to `/api/v1/auth`, SameSite) with double-submit **CSRF protection** for cookie-authenticated writes. API clients can use `Authorization: Bearer` instead.
- **Brute-force protection**: failed sign-ins are limited per account and per IP address (`429` with `Retry-After`).
- **Roles and permissions on every endpoint**: `admin`, `faculty`, `security` (new: campus security and discipline staff) and `student`. Faculty work with attendance; security officers with cameras and policy events; students may read only their own attendance.
- **User administration** for admins: search and filter users, `GET`/`PATCH /api/v1/users/{id}` (role, activation, password reset). Admins cannot remove their own admin role or deactivate themselves; password resets and deactivation end the user's sessions.
- **Authenticated evidence media**: `GET /api/v1/media/{path}` serves snapshots to admins and security officers only, with path-traversal protection. Violations include a `snapshot_url`, and a review records `reviewed_by_id` and `reviewed_at`.
- The live-alerts WebSocket requires an admin or security user; cookie sign-in is accepted only from allowed origins, and rejected sockets close with code `4401`.
- Security headers on every response (`nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`).
- `python -m app.db create-admin` creates the first administrator or recovers a locked-out one. The demo seed adds a security officer and four demo sign-in accounts (`--no-accounts` to skip).
- Migration `0003`: `refresh_tokens` table, sign-in columns on `users`, the `security` role, reviewer columns on `violations`, and stored snapshot paths made relative to the media folder.
- **Web app sign-in**: a sign-in page, a session gate that redirects to it, role-aware navigation, the signed-in user and a sign-out button in the top bar, and a typed API client (`src/lib/api.ts`) that sends cookies and the CSRF header and refreshes expired sessions transparently. The API address follows the page's host name or `NEXT_PUBLIC_API_URL`.
- [`docs/product.md`](docs/product.md) (the product definition: gender-mixing policy, men-only uniform rules, face-recognition attendance, roles, performance targets) and [`docs/authentication.md`](docs/authentication.md).
- 107 new tests (231 in total, 97% coverage): token and password handling, refresh rotation and reuse detection, CSRF, rate limiting, a full role × endpoint permission matrix, media traversal, WebSocket authentication and migration `0003`. Migrations and a live server run were also verified on PostgreSQL 17.

### Changed

- `UNISHIELD_SECRET_KEY` is required when `UNISHIELD_ENVIRONMENT=production` (at least 32 characters). New settings: token lifetimes, `UNISHIELD_COOKIE_SECURE`, sign-in limits.
- The web app no longer calls a hard-coded `http://127.0.0.1:8000`. The violations page shows only events awaiting review and removes an event only when the review succeeded.
- New dependencies: `pyjwt`, `argon2-cffi`, `email-validator`.

### Removed

- The public `/static` mount: evidence images are no longer readable without signing in (A-04).

### Security

- Closes A-04: the API, camera stream and evidence images were reachable by anyone on the network.

## [0.3.0] — 2026-12-15 · Module 3: Database redesign

### Added

- **Alembic migrations**, applied automatically on startup (`UNISHIELD_DATABASE_AUTO_MIGRATE`) or with `python -m app.db upgrade`. Revision `0001` reproduces the prototype schema; `0002` cleans the data and adds the constraints.
- **Automatic upgrade of prototype databases**: a database without migration history is detected, backed up (`unishield.db.bak-<timestamp>`), stamped at the baseline and upgraded. Every clean-up step is logged with a row count.
- **Integrity enforced by the database**: CHECK constraints for every enum and numeric range, NOT NULL on required columns, `UNIQUE (student_id, course_id)` for enrollments and `UNIQUE (session_id, student_id)` for attendance, foreign keys with `ON DELETE CASCADE` (`SET NULL` for session instructors), and indexes for the real query patterns.
- SQLite connections enable foreign keys, write-ahead logging and a busy timeout. DDL runs in real transactions, so a failed migration changes nothing.
- `python -m app.db` command line: `status`, `upgrade`, `seed` (synthetic demo data with `DEMO-` roll numbers; refuses a non-empty database unless `--reset`, which backs up first).
- `GET /health/ready` reports the schema revision and returns 503 when the database has not been migrated.
- `postgres` extra (`psycopg`). The models and migrations are written for PostgreSQL as well; it is verified in CI from Module 5.
- [`docs/database.md`](docs/database.md): ER diagram, integrity rules, migration workflow, legacy upgrade and demo data.
- 38 new tests (124 in total, 97% coverage), including a faithful prototype database with messy data, a downgrade/upgrade round trip, `alembic check`-style model comparison and constraint enforcement.

### Changed

- All stored enum values are lower case. The API validates them with enums: gender, gender allocation, course type, enrollment type, session type and status.
- Timestamps are returned as explicit UTC (`2026-06-17T18:26:40Z`) instead of naive values.
- `users.enrollment_date` is renamed `created_at` (also in the API).
- Course schedules are validated: day names must be real weekdays (case-insensitive) and a slot must end after it starts. Unknown days were previously scheduled on Monday.
- `instructor_id` is optional when creating a session and must refer to a faculty or admin user. Generated sessions no longer point at user 1.
- Deleting a course relies on database cascades.
- The test suite migrates one template database per run and copies it for each test.

### Fixed

- Orphaned and duplicate rows could accumulate because SQLite foreign keys were never enabled; the prototype database held 80 attendance records for deleted sessions (A-12).
- Sessions referenced a student as their instructor.

### Removed

- `Base.metadata.create_all` at startup, replaced by migrations.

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

[Unreleased]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.15.0...HEAD
[0.15.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.11.1...v0.12.0
[0.11.1]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.11.0...v0.11.1
[0.11.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/muhammadtaimoorajmal/unishield-360/releases/tag/v0.1.0
