"""Object-detection metrics, computed the way Ultralytics reports them.

* Predictions are matched to ground-truth boxes of the same class, greedily by
  IoU, at each IoU threshold 0.50, 0.55, …, 0.95.
* Average precision uses 101-point interpolation of the precision envelope,
  integrated with the trapezoidal rule exactly as Ultralytics does, so scores are
  directly comparable with the numbers reported during training. One consequence:
  a *perfect* detector scores :data:`AP_CEILING` (0.995), not 1.0.
* ``mAP50`` is AP at IoU 0.50; ``mAP50-95`` is AP averaged over the ten thresholds.
* Precision, recall and F1 are also reported at the product's *operating point*:
  the confidence threshold the backend uses to raise events (0.4 by default),
  because that is what reviewers actually see.

On top of the standard metrics, :class:`Evaluator` reports what matters for the
two policies: whether a detected person's gender is right (gender mixing) and,
for men, whether uniform compliance is right.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

IOU_THRESHOLDS = np.linspace(0.5, 0.95, 10)


def box_iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pairwise IoU of (N, 4) and (M, 4) arrays of ``x1, y1, x2, y2`` boxes."""
    a = np.asarray(a, dtype=np.float64).reshape(-1, 4)
    b = np.asarray(b, dtype=np.float64).reshape(-1, 4)
    if a.size == 0 or b.size == 0:
        return np.zeros((len(a), len(b)))
    top_left = np.maximum(a[:, None, :2], b[None, :, :2])
    bottom_right = np.minimum(a[:, None, 2:], b[None, :, 2:])
    intersection = np.clip(bottom_right - top_left, 0, None).prod(axis=2)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return intersection / (area_a[:, None] + area_b[None, :] - intersection + 1e-12)


def _greedy_pairs(iou: np.ndarray, threshold: float, strict: bool = False) -> np.ndarray:
    """One-to-one (row, col) pairs with IoU ≥ threshold, highest IoU first."""
    rows, cols = np.nonzero(iou > threshold if strict else iou >= threshold)
    if rows.size == 0:
        return np.zeros((0, 2), dtype=np.int64)
    order = np.argsort(-iou[rows, cols], kind="stable")
    used_rows: set[int] = set()
    used_cols: set[int] = set()
    pairs = []
    for r, c in zip(rows[order].tolist(), cols[order].tolist(), strict=True):
        if r in used_rows or c in used_cols:
            continue
        used_rows.add(r)
        used_cols.add(c)
        pairs.append((r, c))
    return np.array(pairs, dtype=np.int64).reshape(-1, 2)


def match_predictions(
    pred_boxes: np.ndarray,
    pred_classes: np.ndarray,
    gt_boxes: np.ndarray,
    gt_classes: np.ndarray,
    iou_thresholds: np.ndarray = IOU_THRESHOLDS,
) -> np.ndarray:
    """Return an (N_pred, T) boolean array: is prediction i a true positive at threshold t?"""
    correct = np.zeros((len(pred_boxes), len(iou_thresholds)), dtype=bool)
    if len(pred_boxes) == 0 or len(gt_boxes) == 0:
        return correct
    iou = box_iou(gt_boxes, pred_boxes)
    iou = iou * (np.asarray(gt_classes)[:, None] == np.asarray(pred_classes)[None, :])
    for t, threshold in enumerate(iou_thresholds):
        pairs = _greedy_pairs(iou, float(threshold))
        if len(pairs):
            correct[pairs[:, 1], t] = True
    return correct


def average_precision(recall: np.ndarray, precision: np.ndarray) -> float:
    """Area under the precision envelope, 101-point interpolation (Ultralytics)."""
    mrec = np.concatenate(([0.0], recall, [1.0]))
    mpre = np.concatenate(([1.0], precision, [0.0]))
    mpre = np.flip(np.maximum.accumulate(np.flip(mpre)))
    x = np.linspace(0, 1, 101)
    return float(np.trapezoid(np.interp(x, mrec, mpre), x))


#: The score of a perfect detector under this (Ultralytics) integration.
AP_CEILING = average_precision(np.array([1.0]), np.array([1.0]))


@dataclass(slots=True)
class ClassMetrics:
    name: str
    instances: int
    predictions: int  # at the operating confidence
    true_positives: int  # at the operating confidence, IoU 0.5
    precision: float
    recall: float
    f1: float
    ap50: float  # NaN when the class has no ground truth
    ap50_95: float


@dataclass(slots=True)
class PolicyMetrics:
    """Accuracy of what the policies use, over people the model found (IoU ≥ 0.5)."""

    matched_people: int
    gender_correct: int
    male_as_female: int
    female_as_male: int
    matched_men: int  # ground-truth men detected as men
    uniform_correct: int
    violation_missed: int  # man not in uniform predicted compliant
    false_violation: int  # man in uniform predicted not in uniform

    @staticmethod
    def _rate(part: int, whole: int) -> float:
        return part / whole if whole else math.nan

    @property
    def gender_accuracy(self) -> float:
        return self._rate(self.gender_correct, self.matched_people)

    @property
    def uniform_accuracy(self) -> float:
        return self._rate(self.uniform_correct, self.matched_men)


@dataclass(slots=True)
class EvaluationResult:
    class_names: tuple[str, ...]
    images: int
    conf_threshold: float
    classes: list[ClassMetrics]
    confusion: np.ndarray  # rows: predicted (+ background), columns: actual (+ background)
    policy: PolicyMetrics
    missed_people: int
    false_detections: int
    notes: list[str] = field(default_factory=list)

    def _mean(self, values: list[float]) -> float:
        present = [v for v in values if not math.isnan(v)]
        return float(np.mean(present)) if present else math.nan

    @property
    def instances(self) -> int:
        return sum(c.instances for c in self.classes)

    @property
    def map50(self) -> float:
        return self._mean([c.ap50 for c in self.classes])

    @property
    def map50_95(self) -> float:
        return self._mean([c.ap50_95 for c in self.classes])

    @property
    def precision(self) -> float:
        return self._mean([c.precision for c in self.classes if c.instances])

    @property
    def recall(self) -> float:
        return self._mean([c.recall for c in self.classes if c.instances])

    def to_dict(self) -> dict:
        def clean(value: float) -> float | None:
            return None if math.isnan(value) else round(float(value), 4)

        return {
            "images": self.images,
            "instances": self.instances,
            "conf_threshold": self.conf_threshold,
            "overall": {
                "precision": clean(self.precision),
                "recall": clean(self.recall),
                "map50": clean(self.map50),
                "map50_95": clean(self.map50_95),
                "missed_people": self.missed_people,
                "false_detections": self.false_detections,
            },
            "classes": [
                {
                    "name": c.name,
                    "instances": c.instances,
                    "predictions": c.predictions,
                    "true_positives": c.true_positives,
                    "precision": clean(c.precision),
                    "recall": clean(c.recall),
                    "f1": clean(c.f1),
                    "map50": clean(c.ap50),
                    "map50_95": clean(c.ap50_95),
                }
                for c in self.classes
            ],
            "policy": {
                "matched_people": self.policy.matched_people,
                "gender_accuracy": clean(self.policy.gender_accuracy),
                "male_as_female": self.policy.male_as_female,
                "female_as_male": self.policy.female_as_male,
                "matched_men": self.policy.matched_men,
                "uniform_accuracy": clean(self.policy.uniform_accuracy),
                "violation_missed": self.policy.violation_missed,
                "false_violation": self.policy.false_violation,
            },
            "confusion_matrix": {
                "labels": [*self.class_names, "background"],
                "rows_predicted_columns_actual": self.confusion.astype(int).tolist(),
            },
            "notes": self.notes,
        }


class Evaluator:
    """Accumulates predictions and ground truth image by image.

    Class ids are *role indices*: 0 ``male_compliant``, 1 ``male_violation``,
    2 ``female`` (see :mod:`unishield_ml.dataset`). Male roles are those listed in
    ``male_classes``.
    """

    def __init__(
        self,
        class_names: tuple[str, ...],
        conf_threshold: float = 0.4,
        iou_thresholds: np.ndarray = IOU_THRESHOLDS,
        male_classes: tuple[int, ...] = (0, 1),
        violation_class: int = 1,
    ) -> None:
        self.class_names = class_names
        self.num_classes = len(class_names)
        self.conf_threshold = conf_threshold
        self.iou_thresholds = iou_thresholds
        self.male_classes = frozenset(male_classes)
        self.violation_class = violation_class
        self.images = 0
        self._correct: list[np.ndarray] = []
        self._conf: list[np.ndarray] = []
        self._pred_cls: list[np.ndarray] = []
        self._gt_cls: list[np.ndarray] = []
        self.confusion = np.zeros((self.num_classes + 1, self.num_classes + 1), dtype=np.int64)

    def add(self, predictions: np.ndarray, ground_truth: np.ndarray) -> None:
        """Add one image.

        ``predictions``: (N, 6) ``x1, y1, x2, y2, confidence, class``.
        ``ground_truth``: (M, 5) ``class, x1, y1, x2, y2`` in the same pixel space.
        """
        pred = np.asarray(predictions, dtype=np.float64).reshape(-1, 6)
        gt = np.asarray(ground_truth, dtype=np.float64).reshape(-1, 5)
        self.images += 1
        pred_cls = pred[:, 5].astype(np.int64)
        gt_cls = gt[:, 0].astype(np.int64)

        self._correct.append(
            match_predictions(pred[:, :4], pred_cls, gt[:, 1:], gt_cls, self.iou_thresholds)
        )
        self._conf.append(pred[:, 4])
        self._pred_cls.append(pred_cls)
        self._gt_cls.append(gt_cls)

        operating = pred[:, 4] >= self.conf_threshold
        self._update_confusion(pred[operating, :4], pred_cls[operating], gt[:, 1:], gt_cls)

    def _update_confusion(
        self, pred_boxes: np.ndarray, pred_cls: np.ndarray, gt_boxes: np.ndarray, gt_cls: np.ndarray
    ) -> None:
        background = self.num_classes
        pairs = _greedy_pairs(box_iou(gt_boxes, pred_boxes), 0.5)
        matched_gt = set(pairs[:, 0].tolist())
        matched_pred = set(pairs[:, 1].tolist())
        for g, p in pairs:
            self.confusion[pred_cls[p], gt_cls[g]] += 1
        for g, cls in enumerate(gt_cls):
            if g not in matched_gt:
                self.confusion[background, cls] += 1
        for p, cls in enumerate(pred_cls):
            if p not in matched_pred:
                self.confusion[cls, background] += 1

    def _policy_metrics(self) -> PolicyMetrics:
        n = self.num_classes
        cm = self.confusion[:n, :n]  # matched pairs only
        male = sorted(self.male_classes)
        female = [c for c in range(n) if c not in self.male_classes]
        male_as_female = int(cm[np.ix_(female, male)].sum())
        female_as_male = int(cm[np.ix_(male, female)].sum())
        matched = int(cm.sum())
        men = cm[np.ix_(male, male)]
        violation = self.violation_class
        compliant = [c for c in male if c != violation]
        return PolicyMetrics(
            matched_people=matched,
            gender_correct=matched - male_as_female - female_as_male,
            male_as_female=male_as_female,
            female_as_male=female_as_male,
            matched_men=int(men.sum()),
            uniform_correct=int(np.trace(men)),
            violation_missed=int(cm[np.ix_(compliant, [violation])].sum()),
            false_violation=int(cm[np.ix_([violation], compliant)].sum()),
        )

    def result(self) -> EvaluationResult:
        correct = (
            np.concatenate(self._correct)
            if self._correct
            else np.zeros((0, len(self.iou_thresholds)), dtype=bool)
        )
        conf = np.concatenate(self._conf) if self._conf else np.zeros(0)
        pred_cls = np.concatenate(self._pred_cls) if self._pred_cls else np.zeros(0, np.int64)
        gt_cls = np.concatenate(self._gt_cls) if self._gt_cls else np.zeros(0, np.int64)

        classes: list[ClassMetrics] = []
        notes: list[str] = []
        for c, name in enumerate(self.class_names):
            mine = pred_cls == c
            instances = int((gt_cls == c).sum())
            order = np.argsort(-conf[mine], kind="stable")
            tp = correct[mine][order]
            conf_c = conf[mine][order]

            operating = conf_c >= self.conf_threshold
            tp_op = int(tp[operating, 0].sum()) if tp.size else 0
            n_pred_op = int(operating.sum())
            precision = tp_op / n_pred_op if n_pred_op else (math.nan if not instances else 0.0)
            recall = tp_op / instances if instances else math.nan
            f1 = (
                2 * precision * recall / (precision + recall)
                if instances and n_pred_op and (precision + recall) > 0
                else (math.nan if not instances else 0.0)
            )

            if instances == 0:
                ap = np.full(len(self.iou_thresholds), math.nan)
                notes.append(f"No '{name}' objects in the test set: its AP is not defined.")
            elif tp.size == 0:
                ap = np.zeros(len(self.iou_thresholds))
            else:
                tpc = np.cumsum(tp, axis=0)
                fpc = np.cumsum(~tp, axis=0)
                recall_curve = tpc / instances
                precision_curve = tpc / (tpc + fpc)
                ap = np.array(
                    [
                        average_precision(recall_curve[:, t], precision_curve[:, t])
                        for t in range(len(self.iou_thresholds))
                    ]
                )
            classes.append(
                ClassMetrics(
                    name=name,
                    instances=instances,
                    predictions=n_pred_op,
                    true_positives=tp_op,
                    precision=precision,
                    recall=recall,
                    f1=f1,
                    ap50=float(ap[0]),
                    ap50_95=float(np.mean(ap)) if not np.isnan(ap).all() else math.nan,
                )
            )

        background = self.num_classes
        return EvaluationResult(
            class_names=self.class_names,
            images=self.images,
            conf_threshold=self.conf_threshold,
            classes=classes,
            confusion=self.confusion.copy(),
            policy=self._policy_metrics(),
            missed_people=int(self.confusion[background, :background].sum()),
            false_detections=int(self.confusion[:background, background].sum()),
            notes=notes,
        )
