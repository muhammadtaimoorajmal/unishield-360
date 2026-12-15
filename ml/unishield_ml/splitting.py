"""Leakage-safe dataset splitting and dataset checks.

**Why split by source clip.** Frames from one video clip look almost the same.
If a random split puts some of them in training and others in the test set, the
model is tested on images it has effectively already seen, and the scores say
little about new cameras or new people. The reported metrics of the shipped
model (recall exactly 0.9996 in all 50 epochs, mAP50 0.995 after one epoch) fit
that pattern. Here, every frame of one clip goes to the same split.

**Checks.** :func:`check_dataset` validates every label file, counts objects per
class and finds near-duplicate images that appear in two different splits.
"""

from __future__ import annotations

import random
import shutil
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.cv.taxonomy import POLICY_CLASS_NAMES
from unishield_ml.dataset import (
    SPLITS,
    DatasetConfig,
    LabelError,
    label_path_for,
    list_images,
    read_labels,
    write_classes_txt,
    write_data_yaml,
)
from unishield_ml.frames import GROUP_SEPARATOR, dhash


def group_key(image: Path) -> str:
    """The source clip of a frame: the file name before ``__`` (or the whole stem)."""
    stem = image.stem
    return stem.split(GROUP_SEPARATOR, 1)[0] if GROUP_SEPARATOR in stem else stem


def find_label(image: Path) -> Path:
    """A label next to the image (``a.txt``) or in the parallel ``labels`` tree."""
    beside = image.with_suffix(".txt")
    return beside if beside.exists() else label_path_for(image)


def assign_groups(sizes: dict[str, int], ratios: Sequence[float], seed: int = 0) -> dict[str, int]:
    """Assign whole groups to splits so image counts follow ``ratios`` as closely as possible.

    Deterministic for a given seed. Largest groups are placed first, each into the
    split furthest below its target.
    """
    if len(ratios) != len(SPLITS) or any(r < 0 for r in ratios) or sum(ratios) <= 0:
        raise ValueError("give three non-negative ratios for train, val and test")
    total_ratio = sum(ratios)
    shares = [r / total_ratio for r in ratios]
    names = sorted(sizes)
    random.Random(seed).shuffle(names)
    names.sort(key=lambda g: sizes[g], reverse=True)  # stable: ties keep the shuffle

    total = sum(sizes.values())
    counts = [0] * len(SPLITS)
    assignment: dict[str, int] = {}
    # Make sure each split with a positive share gets at least one group, if possible.
    wanted = [i for i, s in enumerate(shares) if s > 0]
    for split_index, group in zip(sorted(wanted, key=lambda i: shares[i]), names, strict=False):
        assignment[group] = split_index
        counts[split_index] += sizes[group]
    for group in names:
        if group in assignment:
            continue
        deficits = [shares[i] * total - counts[i] if shares[i] > 0 else -np.inf for i in range(3)]
        split_index = int(np.argmax(deficits))
        assignment[group] = split_index
        counts[split_index] += sizes[group]
    return assignment


@dataclass(slots=True)
class SplitSummary:
    images: dict[str, int] = field(default_factory=dict)
    groups: dict[str, int] = field(default_factory=dict)
    objects: dict[str, Counter] = field(default_factory=dict)
    single_frame_groups: int = 0


def split_dataset(
    source: Path,
    out_dir: Path,
    ratios: Sequence[float] = (0.7, 0.15, 0.15),
    seed: int = 0,
    class_names: Sequence[str] = POLICY_CLASS_NAMES,
) -> SplitSummary:
    """Copy a labelled folder into ``out_dir/images|labels/<split>`` grouped by source clip."""
    images = list_images(source)
    if not images:
        raise ValueError(f"no images found in {source}")
    groups: dict[str, list[Path]] = defaultdict(list)
    for image in images:
        groups[group_key(image)].append(image)
    assignment = assign_groups({g: len(v) for g, v in groups.items()}, ratios, seed)

    summary = SplitSummary()
    for split in SPLITS:
        summary.images[split] = 0
        summary.groups[split] = 0
        summary.objects[split] = Counter()
    summary.single_frame_groups = sum(1 for v in groups.values() if len(v) == 1)

    for group, members in sorted(groups.items()):
        split = SPLITS[assignment[group]]
        summary.groups[split] += 1
        for image in members:
            target_image = out_dir / "images" / split / image.name
            target_label = out_dir / "labels" / split / f"{image.stem}.txt"
            target_image.parent.mkdir(parents=True, exist_ok=True)
            target_label.parent.mkdir(parents=True, exist_ok=True)
            if target_image.exists():
                raise FileExistsError(f"two images are named {image.name}; rename one first")
            shutil.copy2(image, target_image)
            label = find_label(image)
            boxes = read_labels(label, len(class_names))
            if label.exists():
                shutil.copy2(label, target_label)
            else:
                target_label.write_text("", encoding="utf-8")
            summary.images[split] += 1
            summary.objects[split].update(class_names[b.class_id] for b in boxes)

    write_data_yaml(out_dir, class_names)
    write_classes_txt(out_dir, class_names)
    return summary


@dataclass(slots=True)
class DuplicatePair:
    first: Path
    second: Path
    distance: int


@dataclass(slots=True)
class CheckReport:
    images: dict[str, int] = field(default_factory=dict)
    background_images: dict[str, int] = field(default_factory=dict)
    objects: dict[str, Counter] = field(default_factory=dict)
    label_errors: list[str] = field(default_factory=list)
    unreadable_images: list[Path] = field(default_factory=list)
    clips_in_several_splits: dict[str, list[str]] = field(default_factory=dict)
    cross_split_duplicates: list[DuplicatePair] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (
            self.label_errors
            or self.unreadable_images
            or self.clips_in_several_splits
            or self.cross_split_duplicates
        )


def _hashes(images: list[Path], report: CheckReport) -> tuple[list[Path], np.ndarray]:
    kept, values = [], []
    for image in images:
        pixels = cv2.imread(str(image), cv2.IMREAD_GRAYSCALE)
        if pixels is None:
            report.unreadable_images.append(image)
            continue
        kept.append(image)
        values.append(dhash(pixels))
    return kept, np.array(values, dtype=np.uint64)


def check_dataset(
    config: DatasetConfig, max_hash_distance: int = 4, max_pairs: int = 200
) -> CheckReport:
    """Validate labels, count classes and look for leakage between splits."""
    report = CheckReport()
    split_hashes: dict[str, tuple[list[Path], np.ndarray]] = {}
    clips: dict[str, set[str]] = defaultdict(set)

    for split in SPLITS:
        if split not in config.splits:
            continue
        images = config.images(split)
        report.images[split] = len(images)
        report.objects[split] = Counter()
        background = 0
        for image in images:
            clips[group_key(image)].add(split)
            try:
                boxes = read_labels(label_path_for(image), len(config.names))
            except LabelError as exc:
                report.label_errors.append(str(exc))
                continue
            if not boxes:
                background += 1
            report.objects[split].update(config.names[b.class_id] for b in boxes)
        report.background_images[split] = background
        split_hashes[split] = _hashes(images, report)

    report.clips_in_several_splits = {
        clip: sorted(splits, key=SPLITS.index)
        for clip, splits in sorted(clips.items())
        if len(splits) > 1
    }

    present = [s for s in SPLITS if s in split_hashes]
    for i, first in enumerate(present):
        for second in present[i + 1 :]:
            paths_a, hashes_a = split_hashes[first]
            paths_b, hashes_b = split_hashes[second]
            if not len(hashes_a) or not len(hashes_b):
                continue
            for a, value in enumerate(hashes_a):
                distances = np.bitwise_count(np.bitwise_xor(hashes_b, value))
                for b in np.nonzero(distances <= max_hash_distance)[0]:
                    if len(report.cross_split_duplicates) >= max_pairs:
                        return report
                    report.cross_split_duplicates.append(
                        DuplicatePair(paths_a[a], paths_b[int(b)], int(distances[b]))
                    )
    return report
