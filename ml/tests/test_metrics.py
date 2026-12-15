from __future__ import annotations

import math

import numpy as np
import pytest

from unishield_ml.evaluation import wilson_interval
from unishield_ml.metrics import (
    AP_CEILING,
    Evaluator,
    average_precision,
    box_iou,
    match_predictions,
)

NAMES = ("male_compliant", "male_violation", "female")
MALE_OK, MALE_BAD, FEMALE = 0, 1, 2


def pred(*rows):
    return np.array(rows, dtype=np.float64).reshape(-1, 6)


def gt(*rows):
    return np.array(rows, dtype=np.float64).reshape(-1, 5)


# --------------------------------------------------------------------------- IoU
def test_box_iou_values() -> None:
    a = np.array([[0, 0, 10, 10]])
    b = np.array([[0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30]])
    assert box_iou(a, b)[0] == pytest.approx([1.0, 50 / 150, 0.0])
    assert box_iou(np.zeros((0, 4)), b).shape == (0, 3)


def test_match_predictions_is_one_to_one_and_class_aware() -> None:
    gt_boxes = np.array([[0, 0, 10, 10]])
    pred_boxes = np.array([[0, 0, 10, 10], [0, 0, 10, 10], [0, 0, 10, 10]])
    correct = match_predictions(
        pred_boxes, np.array([0, 0, 1]), gt_boxes, np.array([0]), np.array([0.5])
    )
    # Only one prediction can claim the single ground-truth box; wrong class never matches.
    assert correct[:, 0].tolist().count(True) == 1
    assert not correct[2, 0]


# --------------------------------------------------------------------------- AP
def test_average_precision_perfect_and_empty() -> None:
    # Ultralytics-compatible integration: a perfect detector scores 0.995, not 1.0.
    assert round(AP_CEILING, 3) == 0.995
    assert average_precision(np.array([1.0]), np.array([1.0])) == pytest.approx(AP_CEILING)
    assert average_precision(np.array([0.0]), np.array([0.0])) == pytest.approx(0.0, abs=1e-9)


def test_perfect_detections_score_one() -> None:
    evaluator = Evaluator(NAMES)
    evaluator.add(
        pred([0, 0, 10, 20, 0.9, MALE_OK], [50, 0, 60, 20, 0.8, FEMALE]),
        gt([MALE_OK, 0, 0, 10, 20], [FEMALE, 50, 0, 60, 20]),
    )
    result = evaluator.result()
    male, violation, female = result.classes
    assert male.ap50 == pytest.approx(AP_CEILING)
    assert female.ap50_95 == pytest.approx(AP_CEILING)
    assert male.precision == male.recall == 1.0
    assert math.isnan(violation.ap50)  # no ground truth for this class
    assert any("male_violation" in note for note in result.notes)
    assert result.map50 == pytest.approx(AP_CEILING)  # mean over classes that are present
    assert result.policy.gender_accuracy == 1.0
    assert result.missed_people == result.false_detections == 0


def test_false_positive_ranked_first_halves_ap() -> None:
    evaluator = Evaluator(NAMES)
    evaluator.add(
        pred([100, 100, 110, 110, 0.9, FEMALE], [0, 0, 10, 10, 0.8, FEMALE]),
        gt([FEMALE, 0, 0, 10, 10]),
    )
    female = evaluator.result().classes[FEMALE]
    assert 0.49 < female.ap50 < 0.52
    assert female.precision == 0.5
    assert female.recall == 1.0
    assert female.f1 == pytest.approx(2 / 3)


def test_true_positive_ranked_first_keeps_full_ap() -> None:
    evaluator = Evaluator(NAMES)
    evaluator.add(
        pred([0, 0, 10, 10, 0.9, FEMALE], [100, 100, 110, 110, 0.8, FEMALE]),
        gt([FEMALE, 0, 0, 10, 10]),
    )
    assert evaluator.result().classes[FEMALE].ap50 == pytest.approx(AP_CEILING)


def test_map50_95_counts_only_thresholds_the_box_passes() -> None:
    # IoU 0.775 (kept off a threshold boundary) -> TP at 0.50…0.75, 6 of the 10 thresholds.
    evaluator = Evaluator(NAMES)
    evaluator.add(pred([0, 0, 10, 15.5, 0.9, MALE_OK]), gt([MALE_OK, 0, 0, 10, 20]))
    male = evaluator.result().classes[MALE_OK]
    assert male.ap50 == pytest.approx(AP_CEILING)
    assert male.ap50_95 == pytest.approx(0.6 * AP_CEILING)


def test_operating_threshold_filters_precision_and_recall() -> None:
    evaluator = Evaluator(NAMES, conf_threshold=0.5)
    evaluator.add(pred([0, 0, 10, 10, 0.3, FEMALE]), gt([FEMALE, 0, 0, 10, 10]))
    female = evaluator.result().classes[FEMALE]
    assert female.ap50 == pytest.approx(AP_CEILING)  # the curve still sees the weak box
    assert female.recall == 0.0  # but it is below the operating threshold
    assert female.predictions == 0
    assert evaluator.result().missed_people == 1


def test_missed_people_and_false_detections() -> None:
    evaluator = Evaluator(NAMES)
    evaluator.add(pred([300, 300, 320, 340, 0.9, MALE_OK]), gt([FEMALE, 0, 0, 10, 10]))
    evaluator.add(pred(), gt())  # a background image with nothing in it
    result = evaluator.result()
    assert result.images == 2
    assert result.missed_people == 1
    assert result.false_detections == 1
    assert result.classes[FEMALE].ap50 == 0.0


def test_policy_metrics_for_gender_and_uniform_mistakes() -> None:
    evaluator = Evaluator(NAMES)
    evaluator.add(
        pred(
            [0, 0, 10, 20, 0.9, MALE_BAD],  # compliant man reported as violation
            [20, 0, 30, 20, 0.9, MALE_OK],  # violating man reported as compliant
            [40, 0, 50, 20, 0.9, MALE_OK],  # woman reported as a man
            [60, 0, 70, 20, 0.9, FEMALE],  # man reported as a woman
            [80, 0, 90, 20, 0.9, FEMALE],  # correct
        ),
        gt(
            [MALE_OK, 0, 0, 10, 20],
            [MALE_BAD, 20, 0, 30, 20],
            [FEMALE, 40, 0, 50, 20],
            [MALE_OK, 60, 0, 70, 20],
            [FEMALE, 80, 0, 90, 20],
        ),
    )
    policy = evaluator.result().policy
    assert policy.matched_people == 5
    assert policy.female_as_male == 1
    assert policy.male_as_female == 1
    assert policy.gender_accuracy == pytest.approx(3 / 5)
    assert policy.matched_men == 2
    assert policy.uniform_correct == 0
    assert policy.violation_missed == 1
    assert policy.false_violation == 1


def test_result_dict_is_json_ready() -> None:
    evaluator = Evaluator(NAMES)
    evaluator.add(pred([0, 0, 10, 10, 0.9, FEMALE]), gt([FEMALE, 0, 0, 10, 10]))
    data = evaluator.result().to_dict()
    assert data["classes"][MALE_OK]["map50"] is None  # NaN becomes null
    assert data["confusion_matrix"]["labels"][-1] == "background"
    assert data["overall"]["map50"] == round(AP_CEILING, 4)


def test_empty_evaluator() -> None:
    result = Evaluator(NAMES).result()
    assert result.images == 0
    assert math.isnan(result.map50)
    assert math.isnan(result.policy.gender_accuracy)


def test_wilson_interval() -> None:
    low, high = wilson_interval(8, 10)
    assert low == pytest.approx(0.490, abs=1e-3)
    assert high == pytest.approx(0.943, abs=1e-3)
    assert all(math.isnan(v) for v in wilson_interval(0, 0))
