"""YOLO-format datasets: label files, ``data.yaml`` and class-role mapping.

A YOLO label file has one line per object: ``class_id cx cy w h``, with the box
centre and size normalised to [0, 1] by the image width and height. Label files
sit next to the images in a parallel ``labels`` tree (Ultralytics convention):
``images/test/a.jpg`` ↔ ``labels/test/a.txt``.

Evaluation works in *policy-role* space (see ``app.cv.taxonomy``): dataset class
names and model class names are both mapped to the three roles, so a dataset
labelled ``male_compliant / male_violation / female`` can score a model whose
classes are called ``Male_Compliant / Male_Violation / Female`` in another order.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

from app.cv.taxonomy import POLICY_CLASS_NAMES, PolicyRole, role_for_name

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp"})
VIDEO_SUFFIXES = frozenset({".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"})
SPLITS = ("train", "val", "test")
ROLE_INDEX = {role: index for index, role in enumerate(PolicyRole)}


class LabelError(ValueError):
    """A label file line is malformed."""


@dataclass(frozen=True, slots=True)
class YoloBox:
    class_id: int
    cx: float
    cy: float
    w: float
    h: float

    def to_xyxy(self, width: int, height: int) -> tuple[float, float, float, float]:
        return (
            (self.cx - self.w / 2) * width,
            (self.cy - self.h / 2) * height,
            (self.cx + self.w / 2) * width,
            (self.cy + self.h / 2) * height,
        )

    @classmethod
    def from_xyxy(cls, class_id: int, box: Sequence[float], width: int, height: int) -> YoloBox:
        x1, y1, x2, y2 = (float(v) for v in box)
        x1, x2 = max(0.0, min(x1, width)), max(0.0, min(x2, width))
        y1, y2 = max(0.0, min(y1, height)), max(0.0, min(y2, height))
        return cls(
            class_id,
            (x1 + x2) / 2 / width,
            (y1 + y2) / 2 / height,
            (x2 - x1) / width,
            (y2 - y1) / height,
        )

    def line(self) -> str:
        return f"{self.class_id} {self.cx:.6f} {self.cy:.6f} {self.w:.6f} {self.h:.6f}"


def parse_label_line(line: str, num_classes: int | None = None) -> YoloBox:
    parts = line.split()
    if len(parts) != 5:
        raise LabelError(f"expected 5 values, found {len(parts)}")
    try:
        class_id = int(parts[0])
        cx, cy, w, h = (float(v) for v in parts[1:])
    except ValueError as exc:
        raise LabelError(f"not a number: {exc}") from None
    if class_id < 0 or (num_classes is not None and class_id >= num_classes):
        raise LabelError(f"class id {class_id} is out of range")
    if not all(0.0 <= v <= 1.0 for v in (cx, cy, w, h)):
        raise LabelError("coordinates must be normalised to [0, 1]")
    if w <= 0 or h <= 0:
        raise LabelError("box width and height must be positive")
    return YoloBox(class_id, cx, cy, w, h)


def read_labels(path: Path, num_classes: int | None = None) -> list[YoloBox]:
    """Read a label file; a missing file means "no objects" (a background image)."""
    if not path.exists():
        return []
    boxes = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            boxes.append(parse_label_line(raw, num_classes))
        except LabelError as exc:
            raise LabelError(f"{path}:{number}: {exc}") from None
    return boxes


def write_labels(path: Path, boxes: Iterable[YoloBox]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [box.line() for box in boxes]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def label_path_for(image: Path) -> Path:
    """``…/images/<split>/x.jpg`` → ``…/labels/<split>/x.txt`` (last ``images`` part)."""
    parts = list(image.parts)
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] == "images":
            parts[i] = "labels"
            return Path(*parts).with_suffix(".txt")
    return image.with_suffix(".txt")


def list_images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES)


def list_videos(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*") if p.suffix.lower() in VIDEO_SUFFIXES)


@dataclass(frozen=True, slots=True)
class DatasetConfig:
    """A parsed ``data.yaml``."""

    path: Path  # the file itself
    root: Path
    names: tuple[str, ...]
    splits: dict[str, Path]

    def roles(self) -> list[PolicyRole | None]:
        return [role_for_name(name) for name in self.names]

    def images(self, split: str) -> list[Path]:
        if split not in self.splits:
            raise KeyError(f"{self.path} defines no '{split}' split")
        folder = self.splits[split]
        if folder.is_file():  # a text file listing image paths
            lines = folder.read_text(encoding="utf-8").splitlines()
            return [(self.root / line.strip()).resolve() for line in lines if line.strip()]
        return list_images(folder)


def load_data_yaml(path: Path) -> DatasetConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw_root = Path(data.get("path") or ".")
    root = raw_root if raw_root.is_absolute() else (path.parent / raw_root).resolve()

    names_value = data.get("names")
    if isinstance(names_value, dict):
        names = tuple(str(names_value[k]) for k in sorted(names_value))
    elif isinstance(names_value, list):
        names = tuple(str(n) for n in names_value)
    else:
        raise ValueError(f"{path}: 'names' must be a list or a mapping")

    splits = {split: root / str(data[split]) for split in SPLITS if data.get(split)}
    return DatasetConfig(path=path, root=root, names=names, splits=splits)


def write_data_yaml(folder: Path, names: Sequence[str] = POLICY_CLASS_NAMES) -> Path:
    """Write a ``data.yaml`` for a dataset laid out as ``images/<split>`` + ``labels/<split>``."""
    content = {
        "path": ".",
        **{split: f"images/{split}" for split in SPLITS if (folder / "images" / split).is_dir()},
        "names": dict(enumerate(names)),
    }
    path = folder / "data.yaml"
    header = (
        "# UniShield 360 dataset. Classes follow the policy roles documented in\n"
        "# docs/model-evaluation.md. Generated by unishield_ml.\n"
    )
    path.write_text(header + yaml.safe_dump(content, sort_keys=False), encoding="utf-8")
    return path


def write_classes_txt(folder: Path, names: Sequence[str] = POLICY_CLASS_NAMES) -> Path:
    """``classes.txt`` is what Label Studio and CVAT expect next to YOLO labels."""
    path = folder / "classes.txt"
    path.write_text("\n".join(names) + "\n", encoding="utf-8")
    return path


def to_role_space(
    class_ids: np.ndarray, roles: Sequence[PolicyRole | None]
) -> tuple[np.ndarray, np.ndarray]:
    """Map class ids to role indices (0..2). Returns (role_ids, keep_mask).

    Classes without a role are dropped (``keep_mask`` False), the same way the
    product ignores them.
    """
    lookup = np.array([ROLE_INDEX[r] if r is not None else -1 for r in roles], dtype=np.int64)
    if class_ids.size == 0:
        return class_ids.astype(np.int64), np.zeros(0, dtype=bool)
    mapped = lookup[class_ids.astype(np.int64)]
    keep = mapped >= 0
    return mapped, keep
