"""Draft labels with the current model, for a person to check and correct.

Labelling from scratch is slow; correcting the model's guesses is fast. The output
folder uses the layout that Label Studio, CVAT and Roboflow import as "YOLO":

    out/
    ├── images/      copies of the input images
    ├── labels/      one .txt per image, classes in policy-role order
    └── classes.txt  male_compliant, male_violation, female

**Every draft must be reviewed by a person before it is used for evaluation.**
An uncorrected draft only agrees with the model that made it, so evaluating the
model against it would measure nothing.
"""

from __future__ import annotations

import shutil
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2

from app.cv.detector import PersonDetector
from app.cv.taxonomy import POLICY_CLASS_NAMES, role_for_name
from unishield_ml.dataset import ROLE_INDEX, YoloBox, list_images, write_classes_txt, write_labels


def prelabel(
    source: Path,
    out_dir: Path,
    model_path: Path,
    conf_threshold: float = 0.25,
    nms_iou: float = 0.4,
    progress: Callable[[int, int], None] | None = None,
    engine_options: dict[str, Any] | None = None,
) -> Counter:
    """Write draft labels for every image under ``source``. Returns objects per class."""
    detector = PersonDetector(
        model_path,
        confidence_threshold=conf_threshold,
        nms_iou_threshold=nms_iou,
        **(engine_options or {}),
    )
    if not detector.loaded:
        raise RuntimeError(f"could not load the model {model_path}")
    images = list_images(source)
    if not images:
        raise ValueError(f"no images found in {source}")
    model_roles = [role_for_name(name) for name in detector.taxonomy.class_names]

    counts: Counter = Counter()
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    for index, image in enumerate(images, start=1):
        frame = cv2.imread(str(image))
        if frame is None:
            continue
        height, width = frame.shape[:2]
        boxes = []
        for x1, y1, x2, y2, _conf, class_id in detector.detect(frame):
            role = model_roles[class_id]
            if role is None:
                continue
            boxes.append(YoloBox.from_xyxy(ROLE_INDEX[role], (x1, y1, x2, y2), width, height))
            counts[POLICY_CLASS_NAMES[ROLE_INDEX[role]]] += 1
        target = out_dir / "images" / image.name
        if target.resolve() != image.resolve():
            shutil.copy2(image, target)
        write_labels(out_dir / "labels" / f"{image.stem}.txt", boxes)
        if progress:
            progress(index, len(images))
    write_classes_txt(out_dir)
    return counts
