"""Shared fixtures for the ML tooling tests. No test opens a camera."""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

os.environ.setdefault("UNISHIELD_CAMERA_ENABLED", "false")

from app.core.config import REPO_ROOT

MODEL_PATH = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"
requires_model = pytest.mark.skipif(
    not MODEL_PATH.exists(),
    reason="model weights not downloaded (python scripts/download_weights.py)",
)


def textured(seed: int, size: tuple[int, int] = (320, 240)) -> np.ndarray:
    """A sharp, distinctive synthetic image (random blocks)."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, (size[1] // 16, size[0] // 16, 3), dtype=np.uint8)
    return cv2.resize(small, size, interpolation=cv2.INTER_NEAREST)


def write_video(path: Path, frames: list[np.ndarray], fps: float = 10.0) -> Path:
    height, width = frames[0].shape[:2]
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (width, height))
    for frame in frames:
        writer.write(frame)
    writer.release()
    return path


@pytest.fixture
def make_dataset(tmp_path: Path):
    """Build a small YOLO dataset: ``{split: {image_name: [label lines]}}``."""

    def build(
        layout: dict[str, dict[str, list[str]]],
        names: tuple[str, ...] = ("male_compliant", "male_violation", "female"),
    ) -> Path:
        root = tmp_path / "dataset"
        seed = 0
        for split, images in layout.items():
            for name, lines in images.items():
                seed += 1
                image = root / "images" / split / f"{name}.jpg"
                image.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(image), textured(seed, (640, 480)))
                label = root / "labels" / split / f"{name}.txt"
                label.parent.mkdir(parents=True, exist_ok=True)
                label.write_text("\n".join(lines) + "\n", encoding="utf-8")
        splits = "\n".join(f"{s}: images/{s}" for s in layout)
        names_yaml = "\n".join(f"  {i}: {n}" for i, n in enumerate(names))
        (root / "data.yaml").write_text(
            f"path: .\n{splits}\nnames:\n{names_yaml}\n", encoding="utf-8"
        )
        return root / "data.yaml"

    return build
