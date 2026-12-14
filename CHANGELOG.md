# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Each `0.N.0` release corresponds to roadmap module *N* (see [`docs/roadmap.md`](docs/roadmap.md)).

## [Unreleased]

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

[Unreleased]: https://github.com/muhammadtaimoorajmal/unishield-360/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/muhammadtaimoorajmal/unishield-360/releases/tag/v0.1.0
