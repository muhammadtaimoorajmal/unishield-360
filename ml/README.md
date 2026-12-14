# UniShield 360 — Machine Learning Workspace

This folder holds everything about the UniShield detection model: the weights (downloaded, not committed), the model card below, and data-collection tooling. Reproducible training and evaluation scripts arrive in Modules 13–14 of the [roadmap](../docs/roadmap.md).

```text
ml/
├── weights/          Model files (git-ignored) + SHA256SUMS
└── tools/
    └── collect_frames.py   Capture webcam / IP-camera frames for dataset building
```

## Getting the weights

The weights are published as assets of the [`models-r17`](https://github.com/muhammadtaimoorajmal/unishield-360/releases/tag/models-r17) GitHub Release and are verified against [`weights/SHA256SUMS`](weights/SHA256SUMS):

```bash
python scripts/download_weights.py         # runtime model (ONNX) only
python scripts/download_weights.py --all   # + PyTorch checkpoints for fine-tuning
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
| **Task** | Object detection |
| **Input** | 640 × 640 RGB, values scaled to [0, 1] |
| **Output (ONNX)** | `(1, 11, 8400)`: 4 box values (cx, cy, w, h in input pixels) + 7 class scores for each of 8,400 anchors. **No NMS** is included in the graph |
| **Framework** | Ultralytics 8.4.75 |
| **Trained** | 2026-06-22 on Google Colab · ONNX exported 2026-06-24 |

### Classes

| ID | Name |
| --- | --- |
| 0 | `Civilian` |
| 1 | `Formal` |
| 2 | `Org Shirt` |
| 3 | `Uniform` |
| 4 | `Male_Compliant` |
| 5 | `Male_Violation` |
| 6 | `Female` |

> [!CAUTION]
> **Interim class interpretation.** The prototype assumed a 3-class model and, because of a decoding bug, labelled every detection as class 0 (audit A-01, A-22). Since v0.2.0 the backend decodes all 7 classes correctly (`backend/app/cv/classes.py`). Only `Male_Compliant`, `Male_Violation` and `Female` drive policy for now; the garment classes `Civilian`, `Formal`, `Org Shirt` and `Uniform` are detected and drawn but marked *policy pending* until the class taxonomy is documented and evaluated in Module 14. See [audit §4](../docs/project-audit.md#4-computer-vision-pipeline).

### Training configuration

Recovered from the checkpoint's embedded `train_args`:

| Parameter | Value |
| --- | --- |
| Initial weights | Run 16 best checkpoint (this run is a fine-tune) |
| Dataset config | `fixed_data_17.yaml` (not yet in the repository) |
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
> **Treat these numbers as unverified.** Recall stayed at exactly 0.99962 in every one of the 50 epochs, and mAP50 was already 0.995 after epoch 1. That pattern usually means the validation set is too easy or overlaps with the training set. A likely cause is near-duplicate video frames landing on both sides of a random split. Real-world accuracy is unknown until Module 14 adds a held-out test set with scene-level splitting and per-class metrics.

### Intended use and limitations

- **Intended use:** flag *possible* dress-code issues in campus camera feeds **for human review**.
- **Not intended for:** automated disciplinary decisions, identifying individuals, or determining any person's gender identity.
- **Known limitations:**
  - The training data came from a limited number of cameras and scenes, so performance under other lighting, viewpoints and crowd densities is unknown.
  - The class set mixes garment categories with gender-and-compliance categories, which needs a documented labelling guide.
  - Gender-related classes reflect visual presentation only and can be wrong.

## Collecting new data

```bash
python ml/tools/collect_frames.py      # saves a frame every 3 s to ./dataset_images (git-ignored)
```

Only collect images of people who have been informed and have consented, under your institution's approval.
