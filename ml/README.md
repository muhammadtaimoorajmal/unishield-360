# UniShield 360: machine-learning workspace

This folder holds everything about UniShield's optional **custom detector**, a YOLOv8n model trained on the policy classes (`UNISHIELD_DETECTOR=custom`). The default perception stack (YOLOX and SigLIP, pretrained, no training needed) is described in [docs/models.md](../docs/models.md); on real-world footage it replaced this model, which scored 0 of 31 scenario checks.

Here you find:

- the weights (downloaded, not committed);
- the model card below;
- `unishield_ml`, the tools to capture data, label it, check it, evaluate the model, retrain it and measure its speed.

The tools run the backend's own detector (`backend/app/cv/detector.py`), so an evaluation measures exactly what the product runs. The full workflow, the labelling guide and the evaluation protocol are in [docs/model-evaluation.md](../docs/model-evaluation.md).

```text
ml/
├── unishield_ml/          Python package: python -m unishield_ml <command>
│   ├── cli.py             Command line
│   ├── dataset.py         YOLO labels, data.yaml, class-to-role mapping
│   ├── frames.py          Camera capture, frame extraction, blur and duplicate filters
│   ├── prelabel.py        Draft labels from the model, for a person to correct
│   ├── splitting.py       Split by source clip; dataset checks and leakage detection
│   ├── metrics.py         Precision, recall, mAP (Ultralytics-compatible), policy metrics
│   ├── evaluation.py      Evaluation runs and reports
│   ├── training.py        Reproducible training and ONNX export (Ultralytics)
│   └── benchmark.py       Detection speed
├── configs/
│   └── yolov8n-policy.yaml   Training recipe
├── tests/                 pytest suite (no camera, no GPU needed)
├── weights/               Model files (git-ignored) + SHA256SUMS
├── datasets/              Your data (git-ignored: contains images of people)
└── runs/                  Evaluation reports and training runs (git-ignored)
```

## Setup

The tools install on top of the backend:

```bash
pip install -e backend
pip install -e "ml[dev]"            # add ,train for training: "ml[dev,train]"
python scripts/download_models.py custom
python -m unishield_ml --help
```

## Commands

| Command | What it does |
| --- | --- |
| `info` | Shows the model's classes, read from its metadata, and the policy role of each |
| `capture` | Saves a frame from a webcam or IP camera every few seconds (headless) |
| `extract` | Pulls one sharp, distinct frame per second (configurable) out of video clips |
| `prelabel` | Drafts YOLO labels with the current model, for a person to check and correct |
| `split` | Splits a labelled folder into train/val/test, keeping every clip in one split |
| `check` | Validates labels, counts classes and finds clips or near-identical images shared between splits |
| `evaluate` | Scores the model on a labelled split: per-class precision, recall, mAP, gender and uniform accuracy, confusion matrix, images of mistakes |
| `train` | Trains a detector from the recipe; refuses leaked or invalid datasets; exports and verifies ONNX |
| `export` | Exports a `.pt` checkpoint to ONNX, or verifies an existing `.onnx`, the way the backend loads it |
| `benchmark` | Times pre-processing, network and decoding on this machine |

Tests: `cd ml && pytest`.

## Getting the weights

The weights are published as assets of the [`models-r17`](https://github.com/muhammadtaimoorajmal/unishield-360/releases/tag/models-r17) GitHub Release and are verified against [`weights/SHA256SUMS`](weights/SHA256SUMS):

```bash
python scripts/download_models.py custom                   # runtime model (ONNX) only
python scripts/download_models.py custom custom-training   # + PyTorch checkpoints for fine-tuning
```

| File | Format | Size | Purpose |
| --- | --- | --- | --- |
| `unishield-yolov8n.onnx` | ONNX (FP32) | 12.3 MB | Runtime inference (backend) |
| `unishield-yolov8n.pt` | PyTorch (FP16) | 6.3 MB | Best checkpoint (highest mAP50-95), for fine-tuning |
| `unishield-yolov8n-last.pt` | PyTorch (FP16) | 6.3 MB | Final-epoch checkpoint |

---

## Model card

### Overview

| | |
| --- | --- |
| **Model** | UniShield detector, training run 17 (`unishield_model_run_17`) |
| **Architecture** | Ultralytics YOLOv8n: depth multiple 0.33, width multiple 0.25, C2f backbone, SPPF, anchor-free Detect head (`reg_max` 16) |
| **Task** | Object detection: people, with their policy role |
| **Input** | 640 × 640 RGB, letterboxed (centred, grey 114 padding), values scaled to [0, 1] |
| **Output (ONNX)** | `(1, 11, 8400)`: 4 box values (cx, cy, w, h in input pixels) + 7 class scores for each of 8,400 anchors. **No NMS** is included in the graph |
| **Metadata** | Ultralytics export metadata, including class names, which the backend reads at start-up |
| **Framework** | Ultralytics 8.4.75 |
| **Trained** | 2026-06-22 on Google Colab · ONNX exported 2026-06-24 |

### Classes and policy roles

The backend resolves classes **by name** (`backend/app/cv/taxonomy.py`) and scores only classes that carry a policy role. Run `python -m unishield_ml info` to see this mapping for any model.

| ID | Name | Policy role | Used for |
| --- | --- | --- | --- |
| 0 | `Civilian` | none (ignored) | — |
| 1 | `Formal` | none (ignored) | — |
| 2 | `Org Shirt` | none (ignored) | — |
| 3 | `Uniform` | none (ignored) | — |
| 4 | `Male_Compliant` | `male_compliant` | Gender mixing |
| 5 | `Male_Violation` | `male_violation` | Gender mixing, uniform compliance |
| 6 | `Female` | `female` | Gender mixing |

`male_compliant` means a man in the uniform: a **white shirt with grey or black trousers**. The uniform policy applies to men only.

Classes 0–3 are leftovers from an earlier dataset and are not part of the product (audit A-01). Since v0.9.0 the detector picks each box's class among the three policy classes only, so the leftover classes can never produce a detection or an event. The next retraining should use a three-class dataset (`male_compliant`, `male_violation`, `female`); the backend needs no change for that, because it reads the names from the new model.

### Training configuration

Recovered from the checkpoint's embedded `train_args`. The reproducible recipe for the next training run, [`configs/yolov8n-policy.yaml`](configs/yolov8n-policy.yaml), keeps these values.

| Parameter | Value |
| --- | --- |
| Initial weights | Run 16 best checkpoint (this run is a fine-tune) |
| Dataset config | `fixed_data_17.yaml` (not in the repository; the dataset stayed on Google Colab) |
| Epochs · batch · image size | 50 · 16 · 640 |
| Optimizer | `auto` → AdamW (peak LR ≈ 8.7 × 10⁻⁴, linear decay, `lrf` 0.01, 3 warm-up epochs) |
| Weight decay · momentum | 5 × 10⁻⁴ · 0.937 |
| Loss gains | box 7.5 · cls 0.5 · dfl 1.5 |
| Augmentation | HSV (0.015 / 0.7 / 0.4), translate 0.1, scale 0.5, horizontal flip 0.5, mosaic 1.0 (off for last 10 epochs), RandAugment, random erasing 0.4 |
| Precision · seed | AMP · seed 0, deterministic |

### Reported validation metrics

| Checkpoint | Precision | Recall | mAP50 | mAP50-95 |
| --- | --- | --- | --- | --- |
| best (epoch 35) | 0.9993 | 0.9996 | 0.9949 | **0.9821** |
| last (epoch 50) | 0.9993 | 0.9996 | 0.9949 | 0.9815 |

> [!WARNING]
> **These numbers do not describe real-world accuracy.**
>
> - With Ultralytics' integration, a perfect detector scores mAP50 **0.995**. The reported 0.9949 is that ceiling.
> - mAP50 was already 0.995 after epoch 1, and recall was exactly 0.99962 in all 50 epochs.
> - The likely cause is near-duplicate video frames landing in both the training and the validation split.
>
> Real-world accuracy is unknown until the model is evaluated on clips it has never seen. The tooling to do that (`extract` → `prelabel` → `split` → `check` → `evaluate`) shipped in v0.9.0; see [docs/model-evaluation.md](../docs/model-evaluation.md). Results will be added here once a campus test set has been labelled.

### Speed

Measured with `python -m unishield_ml benchmark --compare` on the development laptop (Intel Core i5-1334U, 640 × 480 frames, total detection time per frame):

| Engine and device | Network | Total | Frames per second |
| --- | ---: | ---: | ---: |
| OpenVINO · Intel Iris Xe graphics, FP32 | 13.7 ms | 16.4 ms | 61 |
| OpenVINO · Intel Iris Xe graphics, FP16 | 9.5 ms | 12.1 ms | 82 |
| ONNX Runtime · CPU | 32.6 ms | 36.5 ms | 27 |
| OpenCV 5.1 DNN · CPU | 37.0 ms | 40.0 ms | 25 |
| OpenVINO · CPU | 40.0 ms | 42.9 ms | 23 |

The backend picks the fastest engine automatically (`UNISHIELD_INFERENCE_ENGINE=auto`). All engines return the same boxes and scores as OpenCV to within 0.001 (FP32); FP16 on a GPU can move boxes by a few pixels, so it is opt-in. v0.9.0 ran OpenCV 4.14 at 70.9 ms per frame.

### Intended use and limitations

- **Intended use:** flag *possible* gender-mixing and uniform-policy situations in campus camera feeds **for human review**.
- **Not intended for:** automated disciplinary decisions, identifying individuals, or determining anyone's gender identity.
- **Known limitations:**
  - The training data came from a limited number of cameras and scenes, so performance under other lighting, viewpoints and crowd densities is unknown.
  - Gender is inferred from visual presentation only and can be wrong.
  - Uniform compliance depends on colour, so strong coloured lighting or white balance problems can cause errors.

## Collecting new data

```bash
python -m unishield_ml capture --source 0 --duration 30 --session gate-morning-01
python -m unishield_ml extract path/to/clips
```

Only collect images of people who have been informed and have consented, under your institution's approval. See [Privacy and consent](../docs/model-evaluation.md#privacy-and-consent).
