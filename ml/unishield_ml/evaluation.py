"""Evaluate the detector on a labelled test set, exactly as the product runs it.

The backend's own :class:`app.cv.detector.PersonDetector` makes the predictions,
with the same pre-processing, class restriction and NMS as live monitoring, so
the numbers describe the shipped behaviour rather than a separate re-implementation.
Boxes are compared as the model outputs them, before the overlay's upward
"head" extension.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.cv.detector import PersonDetector
from app.cv.taxonomy import POLICY_CLASS_NAMES, role_for_name
from unishield_ml.dataset import DatasetConfig, label_path_for, read_labels, to_role_space
from unishield_ml.metrics import EvaluationResult, Evaluator, box_iou

# Ultralytics evaluates with a near-zero threshold so the precision-recall curve is
# complete; the operating threshold is applied separately.
CURVE_CONFIDENCE = 0.001
SMALL_TEST_SET = 200  # objects; below this, scores swing a lot between test sets


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def wilson_interval(successes: int, trials: int, z: float = 1.96) -> tuple[float, float]:
    """95 % confidence interval of a proportion (Wilson score interval)."""
    if trials == 0:
        return math.nan, math.nan
    p = successes / trials
    denominator = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denominator
    margin = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return max(0.0, centre - margin), min(1.0, centre + margin)


@dataclass(slots=True)
class EvaluationRun:
    result: EvaluationResult
    model_path: Path
    model_sha256: str
    model_classes: tuple[str, ...]
    data_yaml: Path
    split: str
    nms_iou: float
    mean_inference_ms: float
    engine: str = ""
    skipped_images: list[Path] = field(default_factory=list)
    error_images: list[Path] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))

    def to_dict(self) -> dict:
        return {
            "created_at": self.created_at,
            "model": {
                "file": self.model_path.name,
                "sha256": self.model_sha256,
                "classes": list(self.model_classes),
            },
            "dataset": {"data_yaml": str(self.data_yaml), "split": self.split},
            "settings": {
                "conf_threshold": self.result.conf_threshold,
                "nms_iou": self.nms_iou,
            },
            "runtime": {
                "mean_inference_ms": round(self.mean_inference_ms, 2),
                "engine": self.engine,
                "opencv": cv2.__version__,
                "machine": platform.platform(),
            },
            "skipped_images": [str(p) for p in self.skipped_images],
            **self.result.to_dict(),
        }


def _ground_truth(image: Path, config: DatasetConfig, width: int, height: int) -> np.ndarray:
    boxes = read_labels(label_path_for(image), len(config.names))
    if not boxes:
        return np.zeros((0, 5))
    rows = np.array([[b.class_id, *b.to_xyxy(width, height)] for b in boxes], dtype=np.float64)
    role_ids, keep = to_role_space(rows[:, 0], config.roles())
    rows = rows[keep]
    rows[:, 0] = role_ids[keep]
    return rows


def _predictions(detector: PersonDetector, frame: np.ndarray, model_roles: list) -> np.ndarray:
    detections = detector.detect(frame)
    if not detections:
        return np.zeros((0, 6))
    rows = np.array(detections, dtype=np.float64)
    role_ids, keep = to_role_space(rows[:, 5], model_roles)
    rows = rows[keep]
    rows[:, 5] = role_ids[keep]
    return rows


def _draw_errors(
    frame: np.ndarray, pred: np.ndarray, gt: np.ndarray, conf_threshold: float
) -> tuple[np.ndarray, bool]:
    """Draw ground truth (white) and predictions (green right, red wrong); flag any error."""
    pred = pred[pred[:, 4] >= conf_threshold]
    iou = box_iou(gt[:, 1:], pred[:, :4])
    has_error = False
    canvas = frame.copy()
    for g, row in enumerate(gt):
        x1, y1, x2, y2 = (int(v) for v in row[1:])
        found = iou.shape[1] and iou[g].max() >= 0.5
        has_error |= not found
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (255, 255, 255), 2)
        label = f"GT {POLICY_CLASS_NAMES[int(row[0])]}" + ("" if found else " MISSED")
        cv2.putText(
            canvas, label, (x1 + 3, y2 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1
        )
    for p, row in enumerate(pred):
        x1, y1, x2, y2 = (int(v) for v in row[:4])
        best = int(iou[:, p].argmax()) if iou.shape[0] else -1
        right = best >= 0 and iou[best, p] >= 0.5 and int(gt[best, 0]) == int(row[5])
        has_error |= not right
        color = (60, 170, 40) if right else (40, 40, 220)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        label = f"{POLICY_CLASS_NAMES[int(row[5])]} {row[4]:.2f}"
        cv2.putText(canvas, label, (x1 + 3, y1 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
    return canvas, has_error


def evaluate(
    config: DatasetConfig,
    split: str,
    model_path: Path,
    conf_threshold: float = 0.4,
    nms_iou: float = 0.4,
    errors_dir: Path | None = None,
    max_error_images: int = 100,
    progress: Callable[[int, int], None] | None = None,
    engine_options: dict[str, Any] | None = None,
) -> EvaluationRun:
    """Run the detector on every image of ``split`` and score it against the labels.

    ``engine_options`` (``engine``, ``device``, ``threads``, ``precision``) choose the
    inference engine, as in the backend settings; the default picks the fastest.
    """
    detector = PersonDetector(
        model_path,
        confidence_threshold=CURVE_CONFIDENCE,
        nms_iou_threshold=nms_iou,
        **(engine_options or {}),
    )
    if not detector.loaded:
        raise RuntimeError(f"could not load the model {model_path}")
    if not any(config.roles()):
        raise ValueError(
            f"none of the dataset classes {list(config.names)} is a policy class "
            f"({', '.join(POLICY_CLASS_NAMES)})"
        )
    model_roles = [role_for_name(n) for n in detector.taxonomy.class_names]
    evaluator = Evaluator(POLICY_CLASS_NAMES, conf_threshold=conf_threshold)
    images = config.images(split)
    if not images:
        raise ValueError(f"the '{split}' split has no images")

    skipped: list[Path] = []
    error_images: list[Path] = []
    inference_ms: list[float] = []
    if errors_dir is not None:
        errors_dir.mkdir(parents=True, exist_ok=True)

    for index, image in enumerate(images, start=1):
        frame = cv2.imread(str(image))
        if frame is None:
            skipped.append(image)
            continue
        height, width = frame.shape[:2]
        pred = _predictions(detector, frame, model_roles)
        inference_ms.append(detector.timings.total_ms)
        gt = _ground_truth(image, config, width, height)
        evaluator.add(pred, gt)

        if errors_dir is not None and len(error_images) < max_error_images:
            canvas, has_error = _draw_errors(frame, pred, gt, conf_threshold)
            if has_error:
                target = errors_dir / f"{image.stem}.jpg"
                cv2.imwrite(str(target), canvas)
                error_images.append(target)
        if progress:
            progress(index, len(images))

    result = evaluator.result()
    if skipped:
        result.notes.append(f"{len(skipped)} image(s) could not be read and were skipped.")
    if result.instances < SMALL_TEST_SET:
        result.notes.append(
            f"Only {result.instances} labelled objects: treat the scores as indicative and "
            "read the confidence intervals."
        )
    return EvaluationRun(
        result=result,
        model_path=model_path,
        model_sha256=sha256_of(model_path),
        model_classes=detector.taxonomy.class_names,
        data_yaml=config.path,
        split=split,
        nms_iou=nms_iou,
        mean_inference_ms=float(np.mean(inference_ms)) if inference_ms else 0.0,
        engine=getattr(detector, "engine_label", ""),
        skipped_images=skipped,
        error_images=error_images,
    )


def _pct(value: float) -> str:
    return "n/a" if value is None or math.isnan(value) else f"{value * 100:.1f}%"


def _num(value: float) -> str:
    return "n/a" if value is None or math.isnan(value) else f"{value:.3f}"


def render_markdown(run: EvaluationRun) -> str:
    r = run.result
    lines = [
        "# UniShield detector evaluation",
        "",
        f"- **Date:** {run.created_at}",
        f"- **Model:** `{run.model_path.name}` (SHA-256 `{run.model_sha256[:16]}…`)",
        f"- **Test data:** `{run.data_yaml}`, split `{run.split}`: "
        f"{r.images} images, {r.instances} labelled people",
        f"- **Operating confidence:** {r.conf_threshold} · NMS IoU {run.nms_iou}",
        f"- **Mean detection time:** {run.mean_inference_ms:.1f} ms per image "
        f"({run.engine or 'OpenCV ' + cv2.__version__})",
        "",
        "## Detection",
        "",
        "| Class | People | Precision (95% CI) | Recall (95% CI) | F1 | mAP50 | mAP50-95 |",
        "| --- | ---: | --- | --- | ---: | ---: | ---: |",
    ]
    for c in r.classes:
        p_lo, p_hi = wilson_interval(c.true_positives, c.predictions)
        r_lo, r_hi = wilson_interval(c.true_positives, c.instances)
        precision = f"{_pct(c.precision)} ({_pct(p_lo)}–{_pct(p_hi)})" if c.predictions else "n/a"
        recall = f"{_pct(c.recall)} ({_pct(r_lo)}–{_pct(r_hi)})" if c.instances else "n/a"
        lines.append(
            f"| `{c.name}` | {c.instances} | {precision} | {recall} | {_num(c.f1)} | "
            f"{_num(c.ap50)} | {_num(c.ap50_95)} |"
        )
    lines += [
        f"| **All** | **{r.instances}** | **{_pct(r.precision)}** | **{_pct(r.recall)}** | | "
        f"**{_num(r.map50)}** | **{_num(r.map50_95)}** |",
        "",
        f"People not detected at all: **{r.missed_people}** · "
        f"detections with no person behind them: **{r.false_detections}**.",
        "",
        "## What the policies see",
        "",
        "Among people the model found (IoU ≥ 0.5, operating confidence):",
        "",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Gender correct (gender-mixing policy) | {_pct(r.policy.gender_accuracy)} "
        f"of {r.policy.matched_people} |",
        f"| Men detected as women | {r.policy.male_as_female} |",
        f"| Women detected as men | {r.policy.female_as_male} |",
        f"| Uniform status correct, men only | {_pct(r.policy.uniform_accuracy)} "
        f"of {r.policy.matched_men} |",
        f"| Men out of uniform reported as compliant | {r.policy.violation_missed} |",
        f"| Men in uniform reported as violations | {r.policy.false_violation} |",
        "",
        "## Confusion matrix",
        "",
        "Rows: what the model said. Columns: what was labelled.",
        "",
    ]
    labels = [*r.class_names, "background"]
    lines.append("| Predicted \\ Actual | " + " | ".join(f"`{n}`" for n in labels) + " |")
    lines.append("| --- |" + " ---: |" * len(labels))
    for i, name in enumerate(labels):
        cells = " | ".join(str(int(v)) for v in r.confusion[i])
        lines.append(f"| `{name}` | {cells} |")
    if r.notes:
        lines += ["", "## Notes", ""] + [f"- {note}" for note in r.notes]
    if run.error_images:
        lines += [
            "",
            f"{len(run.error_images)} images with mistakes were saved for review "
            "(white: labelled person, green: correct detection, red: wrong detection).",
        ]
    return "\n".join(lines) + "\n"


def render_summary(run: EvaluationRun) -> str:
    """A short plain-ASCII summary for the terminal."""
    r = run.result
    lines = [
        f"{r.images} images, {r.instances} labelled people, operating confidence "
        f"{r.conf_threshold}",
        "",
        f"{'class':<16}{'people':>8}{'precision':>11}{'recall':>9}{'mAP50':>8}{'mAP50-95':>10}",
    ]
    for c in r.classes:
        lines.append(
            f"{c.name:<16}{c.instances:>8}{_pct(c.precision):>11}{_pct(c.recall):>9}"
            f"{_num(c.ap50):>8}{_num(c.ap50_95):>10}"
        )
    lines += [
        f"{'all':<16}{r.instances:>8}{_pct(r.precision):>11}{_pct(r.recall):>9}"
        f"{_num(r.map50):>8}{_num(r.map50_95):>10}",
        "",
        f"gender correct:  {_pct(r.policy.gender_accuracy)} of {r.policy.matched_people} "
        f"detected people ({r.policy.male_as_female} men as women, "
        f"{r.policy.female_as_male} women as men)",
        f"uniform correct: {_pct(r.policy.uniform_accuracy)} of {r.policy.matched_men} detected "
        f"men ({r.policy.violation_missed} violations missed, {r.policy.false_violation} false)",
        f"missed people:   {r.missed_people}; false detections: {r.false_detections}",
    ]
    lines += [f"note: {note}" for note in r.notes]
    return "\n".join(lines)


def write_reports(run: EvaluationRun, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "evaluation.json"
    md_path = out_dir / "evaluation.md"
    json_path.write_text(json.dumps(run.to_dict(), indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(run), encoding="utf-8")
    return json_path, md_path
