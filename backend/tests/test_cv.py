from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.cv.detector import (
    Detection,
    PersonDetector,
    Timings,
    letterbox,
    unletterbox_boxes,
)
from app.cv.model_info import (
    ModelMetadataError,
    load_model_info,
    parse_class_names,
    read_onnx_metadata,
)
from app.cv.pipeline import VideoPipeline, expand_upwards, is_video_file, snapshot_filename
from app.cv.proximity import CameraModel, GenderMixingAnalyzer, center_distance
from app.cv.taxonomy import (
    DEFAULT_CLASS_NAMES,
    DEFAULT_TAXONOMY,
    POLICY_CLASS_NAMES,
    Gender,
    PolicyRole,
    Taxonomy,
    normalise,
    role_for_name,
)
from app.cv.tracker import ByteTracker, greedy_match, iou_matrix
from app.models import Violation
from tests.conftest import MODEL_PATH, requires_model

MALE_OK, MALE_VIOLATION, FEMALE = 4, 5, 6  # class ids in the shipped model


# --------------------------------------------------------------------------- taxonomy
@pytest.mark.parametrize(
    ("name", "role"),
    [
        ("Male_Compliant", PolicyRole.MALE_COMPLIANT),
        ("male compliant", PolicyRole.MALE_COMPLIANT),
        ("Male-Violation", PolicyRole.MALE_VIOLATION),
        ("male_non_compliant", PolicyRole.MALE_VIOLATION),
        ("Female", PolicyRole.FEMALE),
        ("WOMAN", PolicyRole.FEMALE),
        ("Civilian", None),
        ("Formal", None),
        ("Org Shirt", None),
        ("Uniform", None),
        ("person", None),
    ],
)
def test_role_for_name(name: str, role: PolicyRole | None) -> None:
    assert role_for_name(name) is role


def test_normalise() -> None:
    assert normalise("  Org  Shirt ") == "org_shirt"
    assert normalise("Male-Compliant") == "male_compliant"


def test_shipped_model_taxonomy_uses_only_the_three_policy_classes() -> None:
    taxonomy = DEFAULT_TAXONOMY
    assert taxonomy.policy_class_ids == (MALE_OK, MALE_VIOLATION, FEMALE)
    assert taxonomy.ignored_class_names == ("Civilian", "Formal", "Org Shirt", "Uniform")
    assert taxonomy.missing_roles == ()
    assert taxonomy.meaning(MALE_VIOLATION).uniform_violation
    assert taxonomy.meaning(MALE_OK).gender is Gender.MALE
    assert taxonomy.meaning(FEMALE).gender is Gender.FEMALE
    assert not taxonomy.meaning(FEMALE).uniform_violation
    assert "Civilian" in taxonomy.describe()


def test_taxonomy_resolves_by_name_not_position() -> None:
    # A retrained three-class model in a different order works unchanged.
    taxonomy = Taxonomy(("female", "male_violation", "male_compliant"))
    assert taxonomy.policy_class_ids == (0, 1, 2)
    assert taxonomy.class_id_for(PolicyRole.FEMALE) == 0
    assert taxonomy.class_id_for(PolicyRole.MALE_COMPLIANT) == 2
    assert taxonomy.ignored_class_names == ()


def test_taxonomy_reports_missing_roles_and_unknown_ids() -> None:
    taxonomy = Taxonomy(("person", "Female"))
    assert taxonomy.missing_roles == (PolicyRole.MALE_COMPLIANT, PolicyRole.MALE_VIOLATION)
    assert taxonomy.class_id_for(PolicyRole.MALE_VIOLATION) is None
    unknown = taxonomy.meaning(42)
    assert unknown.role is None and unknown.gender is None
    assert unknown.overlay_label == "CLASS_42"


def test_taxonomy_rejects_two_classes_for_one_role() -> None:
    with pytest.raises(ValueError, match="female"):
        Taxonomy(("Female", "woman"))


def test_policy_class_names_for_labelling() -> None:
    assert POLICY_CLASS_NAMES == ("male_compliant", "male_violation", "female")
    assert len(DEFAULT_CLASS_NAMES) == 7


# --------------------------------------------------------------------------- model metadata
def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _field(number: int, payload: bytes) -> bytes:
    return _varint(number << 3 | 2) + _varint(len(payload)) + payload


def _fake_onnx(metadata: dict[str, str]) -> bytes:
    body = _varint(1 << 3) + _varint(9)  # ir_version = 9 (varint field)
    body += _field(7, b"\x00" * 300)  # a "graph" blob that must be skipped
    body += b"\x45" + b"\x00\x00\x00\x00"  # field 8, fixed32
    body += b"\x49" + b"\x00" * 8  # field 9, fixed64
    for key, value in metadata.items():
        body += _field(14, _field(1, key.encode()) + _field(2, value.encode()))
    return body


def test_read_onnx_metadata_from_synthetic_file(tmp_path: Path) -> None:
    path = tmp_path / "m.onnx"
    path.write_bytes(
        _fake_onnx({"names": "{0: 'female', 1: 'male_violation'}", "imgsz": "[320, 320]"})
    )
    assert read_onnx_metadata(path) == {
        "names": "{0: 'female', 1: 'male_violation'}",
        "imgsz": "[320, 320]",
    }
    info = load_model_info(path, DEFAULT_CLASS_NAMES)
    assert info.from_metadata
    assert info.class_names == ("female", "male_violation")
    assert info.input_size == (320, 320)


def test_read_onnx_metadata_rejects_garbage(tmp_path: Path) -> None:
    path = tmp_path / "bad.onnx"
    path.write_bytes(b"\x0a\xff\xff\xff\xff\x0f")  # length runs past the end
    with pytest.raises(ModelMetadataError):
        read_onnx_metadata(path)
    info = load_model_info(path, DEFAULT_CLASS_NAMES)
    assert not info.from_metadata
    assert info.class_names == DEFAULT_CLASS_NAMES


def test_load_model_info_without_names_or_with_bad_names(tmp_path: Path) -> None:
    plain = tmp_path / "plain.onnx"
    plain.write_bytes(_fake_onnx({"task": "detect"}))
    assert load_model_info(plain, ("a",)).class_names == ("a",)
    broken = tmp_path / "broken.onnx"
    broken.write_bytes(_fake_onnx({"names": "__import__('os')"}))
    assert load_model_info(broken, ("a",)).class_names == ("a",)
    assert load_model_info(tmp_path / "missing.onnx", ("a",)).class_names == ("a",)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("{0: 'a', 1: 'b'}", ("a", "b")),
        ("['x', 'y']", ("x", "y")),
    ],
)
def test_parse_class_names(value: str, expected: tuple[str, ...]) -> None:
    assert parse_class_names(value) == expected


@pytest.mark.parametrize("value", ["{1: 'a'}", "42", "[]", "['', 'b']", "{0: 1}"])
def test_parse_class_names_rejects_invalid(value: str) -> None:
    with pytest.raises(ValueError):
        parse_class_names(value)


@requires_model
def test_shipped_model_metadata() -> None:
    info = load_model_info(MODEL_PATH, ())
    assert info.from_metadata
    assert info.class_names == DEFAULT_CLASS_NAMES
    assert info.input_size == (640, 640)
    assert info.task == "detect"


# --------------------------------------------------------------------------- letterbox
def test_letterbox_centres_and_pads_like_ultralytics() -> None:
    frame = np.full((480, 640, 3), 255, np.uint8)
    padded, ratio, (left, top) = letterbox(frame, 640)
    assert padded.shape == (640, 640, 3)
    assert ratio == 1.0
    assert (left, top) == (0, 80)
    assert (padded[0, 0] == 114).all() and (padded[639, 639] == 114).all()
    assert (padded[320, 320] == 255).all()


def test_unletterbox_round_trip_and_clipping() -> None:
    frame_shape = (480, 640, 3)
    _, ratio, pad = letterbox(np.zeros(frame_shape, np.uint8), 320)  # ratio 0.5, pad (0, 40)
    # A box at frame (100, 100)-(300, 200) is (cx 100, cy 115, w 100, h 50) in input pixels.
    boxes = unletterbox_boxes(np.array([[100.0, 115.0, 100.0, 50.0]]), ratio, pad, frame_shape)
    assert boxes.tolist() == [[100.0, 100.0, 300.0, 200.0]]
    clipped = unletterbox_boxes(np.array([[0.0, 0.0, 100.0, 100.0]]), ratio, pad, frame_shape)
    assert clipped.min() >= 0


def test_expand_upwards_clips_at_frame_top() -> None:
    assert expand_upwards((10, 100, 50, 300, 0.9, 4), 0.5) == (10, 0, 50, 300, 0.9, 4)
    assert expand_upwards((10, 100, 50, 300, 0.9, 4), 0.0) == (10, 100, 50, 300, 0.9, 4)


# --------------------------------------------------------------------------- tracker
def test_iou_matrix_and_greedy_match() -> None:
    a = np.array([[0, 0, 10, 10], [100, 100, 120, 120]], np.float64)
    b = np.array([[101, 101, 121, 121], [0, 0, 10, 5], [500, 500, 510, 510]], np.float64)
    iou = iou_matrix(a, b)
    assert iou[0, 1] == pytest.approx(0.5)
    assert iou[0, 2] == 0
    matches, rows, cols = greedy_match(iou, 0.3)
    assert sorted(matches) == [(0, 1), (1, 0)]
    assert rows == set() and cols == {2}
    assert iou_matrix(a, np.zeros((0, 4))).shape == (2, 0)


def test_tracker_keeps_identity_across_frames() -> None:
    tracker = ByteTracker()
    first = tracker.update([(0, 0, 40, 100, 0.9, 0), (200, 0, 240, 100, 0.8, 0)])
    assert [t["track_id"] for t in first] == [1, 2]  # first frame: shown at once
    moved = tracker.update([(206, 2, 246, 102, 0.8, 0), (4, 1, 44, 101, 0.9, 0)])
    assert {t["track_id"]: t["box"] for t in moved} == {
        1: (4, 1, 44, 101),
        2: (206, 2, 246, 102),
    }


def test_tracker_confirms_new_people_on_their_second_frame() -> None:
    tracker = ByteTracker()
    tracker.update([])
    assert tracker.update([(0, 0, 40, 100, 0.9, 0)]) == []  # tentative
    assert [t["track_id"] for t in tracker.update([(2, 0, 42, 100, 0.9, 0)])] == [1]


def test_tracker_ignores_weak_new_detections_but_keeps_tracks_through_occlusion() -> None:
    tracker = ByteTracker(track_threshold=0.5, new_track_threshold=0.6)
    tracker.update([(0, 0, 40, 100, 0.9, 0), (300, 0, 340, 100, 0.3, 0)])
    assert [t.track_id for t in tracker.tracks] == [1]  # 0.3 never starts a track
    # Partly hidden: the score drops to 0.3, and the low-score stage keeps the identity.
    kept = tracker.update([(3, 0, 43, 100, 0.3, 0)])
    assert [(t["track_id"], t["conf"]) for t in kept] == [(1, 0.3)]


def test_tracker_remembers_lost_tracks_for_a_while() -> None:
    tracker = ByteTracker(max_lost=2)
    tracker.update([(0, 0, 40, 100, 0.9, 0)])
    assert tracker.update([]) == []  # hidden but remembered
    assert tracker.active_ids() == {1}
    assert [t["track_id"] for t in tracker.update([(1, 0, 41, 100, 0.9, 0)])] == [1]
    for _ in range(3):
        tracker.update([])
    assert tracker.active_ids() == set()  # forgotten after max_lost frames
    tracker.update([(0, 0, 40, 100, 0.9, 0)])
    assert tracker.next_id == 3
    tracker.reset()
    assert tracker.tracks == [] and tracker.next_id == 1


def test_tracker_follows_a_walking_person() -> None:
    tracker = ByteTracker()
    ids = set()
    for step in range(30):
        x = 10 + step * 12  # fast walker: 12 px per frame
        for track in tracker.update([(x, 50, x + 40, 150, 0.85, 0)]):
            ids.add(track["track_id"])
    assert ids == {1}


# --------------------------------------------------------------------------- proximity
def test_center_distance() -> None:
    assert center_distance((0, 0, 10, 10), (30, 40, 40, 50)) == pytest.approx(50.0)


def test_camera_model_estimates_metres_from_body_height() -> None:
    camera = CameraModel(640, 480, hfov_deg=90, person_height_m=1.7)  # focal = 320 px
    # A 170 px tall person is 3.2 m away; their feet in the centre put them at x = 0.
    x, z = camera.position((300, 100, 340, 270))
    assert z == pytest.approx(3.2)
    assert x == pytest.approx(0.0)
    # Same size, 160 px to the right: 1.6 m to the side.
    assert camera.distance((300, 100, 340, 270), (460, 100, 500, 270)) == pytest.approx(1.6)
    # Half the size: twice as far away (3.2 m behind).
    assert camera.distance((300, 100, 340, 270), (310, 100, 330, 185)) == pytest.approx(3.2)


def test_camera_model_uses_width_for_people_cut_off_by_the_frame() -> None:
    camera = CameraModel(640, 480, hfov_deg=90)
    # Cut off at the bottom and wider than tall: 160 px for 0.5 m of shoulders.
    _, z = camera.position((200, 200, 360, 480))
    assert z == pytest.approx(320 * 0.5 / 160)


def _people(*items):
    return [{"track_id": t, "box": box, "gender": g} for t, box, g in items]


def test_mixing_needs_a_man_and_a_woman_close_for_long_enough() -> None:
    camera = CameraModel(640, 480, hfov_deg=90)
    analyzer = GenderMixingAnalyzer(distance_m=5.0, min_seconds=1.0)
    people = _people(
        (1, (300, 100, 340, 270), Gender.MALE),
        (2, (380, 100, 420, 270), Gender.FEMALE),  # 0.8 m away
        (3, (100, 100, 140, 270), Gender.MALE),  # 2.8 m from the woman: also close
        (4, (600, 300, 610, 320), Gender.FEMALE),  # tiny: far in the distance
        (5, (320, 100, 360, 270), None),  # not decided: never paired
    )
    close, new = analyzer.update(people, camera, now=0.0)
    assert sorted(p["track_ids"] for p in close) == [(1, 2), (2, 3)]
    assert new == []  # not yet one second
    _, new = analyzer.update(people, camera, now=0.6)
    assert new == []
    close, new = analyzer.update(people, camera, now=1.0)
    assert sorted(p["track_ids"] for p in new) == [(1, 2), (2, 3)]
    pair = next(p for p in new if p["track_ids"] == (1, 2))
    assert (pair["man"], pair["woman"]) == (1, 2)
    assert pair["distance"] == pytest.approx(0.8)
    _, again = analyzer.update(people, camera, now=2.0)
    assert again == []  # reported once while they stay together


def test_mixing_timer_restarts_after_a_separation() -> None:
    camera = CameraModel(640, 480, hfov_deg=90)
    analyzer = GenderMixingAnalyzer(distance_m=5.0, min_seconds=1.0)
    together = _people(
        (1, (300, 100, 340, 270), Gender.MALE), (2, (380, 100, 420, 270), Gender.FEMALE)
    )
    apart = _people((1, (0, 100, 40, 270), Gender.MALE), (2, (600, 300, 610, 320), Gender.FEMALE))
    analyzer.update(together, camera, now=0.0)
    analyzer.update(apart, camera, now=0.5)  # walked apart for over a second
    _, new = analyzer.update(together, camera, now=1.5)  # timer restarted at 1.5
    assert new == []
    _, new = analyzer.update(together, camera, now=2.0)
    assert new == []
    _, new = analyzer.update(together, camera, now=2.5)
    assert [p["track_ids"] for p in new] == [(1, 2)]


def test_mixing_tolerates_a_short_miss() -> None:
    camera = CameraModel(640, 480, hfov_deg=90)
    analyzer = GenderMixingAnalyzer(distance_m=5.0, min_seconds=1.0)
    together = _people(
        (1, (300, 100, 340, 270), Gender.MALE), (2, (380, 100, 420, 270), Gender.FEMALE)
    )
    analyzer.update(together, camera, now=0.0)
    analyzer.update([], camera, now=0.3)  # both missed for a moment
    _, new = analyzer.update(together, camera, now=1.0)
    assert [p["track_ids"] for p in new] == [(1, 2)]


# --------------------------------------------------------------------------- snapshots
def test_snapshot_filename_keeps_full_date_regression_a05() -> None:
    name = snapshot_filename("uniform", datetime(2026, 6, 5, 14, 22, 33, 123456, tzinfo=UTC))
    assert re.fullmatch(r"uniform_20260605_142233_123456_[0-9a-f]{6}\.jpg", name)


def test_snapshot_filenames_are_unique() -> None:
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    assert len({snapshot_filename("proximity", moment) for _ in range(100)}) == 100


# --------------------------------------------------------------------------- detector
def test_detector_without_model_is_disabled(tmp_path: Path) -> None:
    detector = PersonDetector(tmp_path / "missing.onnx")
    assert detector.loaded is False
    assert detector.detect(np.zeros((480, 640, 3), np.uint8)) == []


def _decoder(class_names: tuple[str, ...] = DEFAULT_CLASS_NAMES, threshold: float = 0.4):
    """A detector without a network, for testing the decoding of raw model rows."""
    detector = PersonDetector(Path("missing.onnx"), confidence_threshold=threshold)
    detector.taxonomy = Taxonomy(class_names)
    detector._policy_columns = np.array(detector.taxonomy.policy_class_ids, dtype=np.intp)
    return detector


def _row(cx: float, cy: float, w: float, h: float, scores: list[float]) -> list[float]:
    return [cx, cy, w, h, *scores]


def test_postprocess_ignores_leftover_classes() -> None:
    detector = _decoder()
    rows = np.array(
        [
            # "Uniform" (id 3) scores 0.99 but is not a policy class: male_violation wins.
            _row(320, 320, 100, 200, [0, 0, 0, 0.99, 0.1, 0.6, 0.05]),
            # Only leftover classes score: dropped entirely.
            _row(100, 100, 50, 50, [0.9, 0.9, 0.9, 0.9, 0.0, 0.0, 0.0]),
        ],
        np.float32,
    )
    detections = detector.postprocess(rows, 1.0, (0, 80), (480, 640, 3))
    assert len(detections) == 1
    x1, y1, x2, y2, conf, class_id = detections[0]
    assert (x1, y1, x2, y2) == (270, 140, 370, 340)
    assert conf == pytest.approx(0.6)
    assert class_id == MALE_VIOLATION


def test_postprocess_applies_nms_and_threshold() -> None:
    detector = _decoder(("male_compliant", "male_violation", "female"))
    rows = np.array(
        [
            _row(320, 320, 100, 200, [0.9, 0.0, 0.0]),
            _row(322, 321, 100, 200, [0.0, 0.8, 0.0]),  # same person, lower score: suppressed
            _row(100, 300, 60, 150, [0.0, 0.0, 0.7]),
            _row(500, 300, 60, 150, [0.0, 0.0, 0.3]),  # below threshold
        ],
        np.float32,
    )
    detections = detector.postprocess(rows, 1.0, (0, 0), (640, 640, 3))
    assert [(d[5], round(d[4], 2)) for d in detections] == [(0, 0.9), (2, 0.7)]


def test_postprocess_without_policy_classes_returns_nothing() -> None:
    detector = _decoder(("person", "car"))
    rows = np.array([_row(10, 10, 5, 5, [0.9, 0.9])], np.float32)
    assert detector.postprocess(rows, 1.0, (0, 0), (100, 100, 3)) == []


def test_output_class_count_mismatch_disables_detection(caplog: pytest.LogCaptureFixture) -> None:
    detector = _decoder()
    detector._check_output(4 + 3)  # model says 3 classes, metadata names 7
    assert "Model outputs 3 classes" in caplog.text
    rows = np.array([_row(10, 10, 5, 5, [0.9, 0.9, 0.9])], np.float32)
    assert detector.postprocess(rows, 1.0, (0, 0), (100, 100, 3)) == []


@requires_model
def test_detector_loads_real_model(caplog: pytest.LogCaptureFixture) -> None:
    detector = PersonDetector(MODEL_PATH)
    assert detector.loaded
    assert detector.taxonomy.policy_class_ids == (MALE_OK, MALE_VIOLATION, FEMALE)
    for frame in (np.zeros((480, 640, 3), np.uint8), np.full((720, 1280, 3), 128, np.uint8)):
        assert detector.detect(frame) == []
    assert detector.timings.inference_ms > 0
    assert "Model outputs" not in caplog.text  # output columns agree with the metadata


# --------------------------------------------------------------------------- pipeline
class StubDetector:
    """Returns a fixed list of detections for every frame, optionally slowly."""

    loaded = True
    taxonomy = DEFAULT_TAXONOMY
    engine_label = ""

    def __init__(self, detections: list[Detection], delay: float = 0.0) -> None:
        self.detections = detections
        self.delay = delay

    def detect(self, frame: np.ndarray) -> list[Detection]:
        if self.delay:
            time.sleep(self.delay)
        return list(self.detections)


def make_pipeline(
    app: FastAPI, tmp_path: Path, detections: list[Detection], **kwargs
) -> VideoPipeline:
    options = {
        "camera_id": "test-cam",
        "source": str(tmp_path / "missing.avi"),
        "detector": StubDetector(detections),
        "session_factory": app.state.session_factory,
        "snapshot_dir": tmp_path / "snaps",
        "mirror": False,
        "cooldown_seconds": 60,
        "reconnect_seconds": 0.1,
    }
    options.update(kwargs)
    return VideoPipeline(**options)


def blank_frame() -> np.ndarray:
    return np.zeros((480, 640, 3), np.uint8)


def _run(pipeline: VideoPipeline, frames: int, start: float = 0.0, step: float = 0.1):
    """Process ``frames`` blank frames 0.1 s apart; return all events raised."""
    events = []
    for i in range(frames):
        events += pipeline.process_frame(blank_frame(), now=start + i * step)[1]
    return events


def test_uniform_event_needs_three_frames_then_respects_the_cooldown(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.87, MALE_VIOLATION)])
    assert _run(pipeline, 2) == []  # one or two frames are never enough to decide
    _, events = pipeline.process_frame(blank_frame(), now=0.2)
    assert [e.type.value for e in events] == ["uniform"]
    assert events[0].details == (
        "Man (track 1) not in uniform (white shirt with black or grey trousers)"
    )
    assert events[0].confidence == pytest.approx(0.87)
    assert _run(pipeline, 5, start=0.3) == []  # same track inside the cooldown window
    assert [e.type.value for e in _run(pipeline, 1, start=61.0)] == ["uniform"]


def test_one_bad_frame_never_flips_a_decision(client, app, tmp_path) -> None:
    detector = StubDetector([(100, 100, 200, 300, 0.9, MALE_OK)])
    pipeline = make_pipeline(app, tmp_path, [], detector=detector)
    assert _run(pipeline, 6) == []
    detector.detections = [(100, 100, 200, 300, 0.9, MALE_VIOLATION)]  # one odd frame
    assert _run(pipeline, 1, start=0.6) == []
    assert pipeline.evidence.uniform_ok(1) is True


def test_gender_mixing_event_after_one_second_together(client, app, tmp_path) -> None:
    pipeline = make_pipeline(
        app, tmp_path, [(180, 100, 280, 300, 0.7, FEMALE), (100, 100, 200, 300, 0.9, MALE_OK)]
    )
    # Genders are decided on the third frame (0.2 s); from then on they are together.
    assert _run(pipeline, 12) == []  # up to 1.1 s: not yet a full second
    annotated, events = pipeline.process_frame(blank_frame(), now=1.2)
    assert [e.type.value for e in events] == ["proximity"]
    assert re.fullmatch(
        r"Man \(track 2\) and woman \(track 1\) within \d+\.\d m for 1 s", events[0].details
    )
    assert events[0].confidence == pytest.approx(0.7)  # the weaker of the two detections
    assert annotated.any()  # overlays were drawn
    assert _run(pipeline, 5, start=1.3) == []  # reported once


def test_far_apart_man_and_woman_raise_no_event(client, app, tmp_path) -> None:
    # Two small (distant) people at opposite edges of the frame: well over 5 m apart.
    pipeline = make_pipeline(
        app, tmp_path, [(10, 200, 30, 260, 0.9, MALE_OK), (600, 200, 620, 260, 0.9, FEMALE)]
    )
    assert _run(pipeline, 20) == []


def test_policies_can_be_switched_off(client, app, tmp_path) -> None:
    detections = [(180, 100, 280, 300, 0.7, FEMALE), (100, 100, 200, 300, 0.9, MALE_VIOLATION)]
    pipeline = make_pipeline(app, tmp_path, detections, uniform_enabled=False, mixing_enabled=False)
    assert _run(pipeline, 20) == []


@pytest.mark.parametrize("class_id", [MALE_OK, FEMALE])
def test_compliant_man_or_woman_alone_raise_no_events(client, app, tmp_path, class_id) -> None:
    pipeline = make_pipeline(app, tmp_path, [(10, 100, 60, 300, 0.9, class_id)])
    assert _run(pipeline, 20) == []


def test_head_expansion_applies_before_tracking(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.9, MALE_OK)])
    pipeline.process_frame(blank_frame())
    assert pipeline.tracker.tracks[0].box == (100, 10, 200, 300)
    flat = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.9, MALE_OK)], head_expansion=0)
    flat.process_frame(blank_frame())
    assert flat.tracker.tracks[0].box == (100, 100, 200, 300)


def test_garment_classes_raise_no_events(client, app, tmp_path) -> None:
    pipeline = make_pipeline(
        app, tmp_path, [(100, 100, 200, 300, 0.9, 2), (150, 100, 250, 300, 0.9, 6)]
    )
    assert _run(pipeline, 20) == []


def test_portrait_frames_are_scaled_not_squashed(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [])
    annotated, _ = pipeline.process_frame(np.zeros((1920, 1080, 3), np.uint8))
    assert annotated.shape == (480, 270, 3)


def test_model_summary_reports_classes_and_speed(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [])
    assert pipeline.model_summary() == "3 policy classes"
    pipeline.detector.timings = Timings(1.0, 20.0, 1.0)
    pipeline.process_frame(blank_frame())
    assert pipeline.model_summary() == "3 policy classes · 22 ms/frame"
    pipeline.status.engine = "onnxruntime · CPU"
    assert pipeline.model_summary() == "3 policy classes · onnxruntime · CPU · 22 ms/frame"


def test_camera_summary_reports_rate_and_latency(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [])
    assert pipeline.camera_summary() == "0.0 fps"
    pipeline.status.fps, pipeline.status.latency_ms = 29.64, 41.2
    assert pipeline.camera_summary() == "29.6 fps · 41 ms latency"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (0, False),
        ("0", False),
        ("rtsp://camera.local/stream1", False),
        ("http://camera.local/video.mjpg", False),
        ("C:/videos/demo.mp4", True),
        ("/srv/clips/gate.MKV", True),
        ("clip.avi", True),
        ("notes.txt", False),
    ],
)
def test_is_video_file(source: int | str, expected: bool) -> None:
    assert is_video_file(source) is expected


def test_record_writes_snapshot_and_row(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.8123456, MALE_VIOLATION)])
    events = _run(pipeline, 3)
    pipeline._record(events[0])

    (row,) = db.query(Violation).all()
    assert row.type == "uniform"
    assert row.camera_id == "test-cam"
    assert row.status == "pending"
    assert row.confidence_score == pytest.approx(0.8123)  # the real detection confidence
    assert row.snapshot_path.startswith("violations/")  # relative to the media directory
    filename = row.snapshot_path.removeprefix("violations/")
    assert (tmp_path / "snaps" / filename).is_file()


def _write_test_video(path: Path, frames: int = 15, fps: int = 10) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (320, 240))
    for i in range(frames):
        frame = np.full((240, 320, 3), (i * 10) % 256, np.uint8)
        writer.write(frame)
    writer.release()


def test_pipeline_thread_streams_frames_from_video_source(client, app, tmp_path) -> None:
    video = tmp_path / "clip.avi"
    _write_test_video(video)
    pipeline = make_pipeline(app, tmp_path, [], source=str(video))
    pipeline.start()
    try:
        chunk = next(pipeline.mjpeg_stream(wait_timeout=2.0))
        head, jpeg = chunk.split(b"\r\n\r\n", 1)
        assert head.startswith(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ")
        assert jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\r\n")
        assert int(head.rsplit(b" ", 1)[1]) == len(jpeg) - 2  # the JPEG, without the CRLF
        deadline = time.monotonic() + 5
        while pipeline.status.frames_processed < 5 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert pipeline.status.frames_processed >= 5
        assert pipeline.status.camera_connected
    finally:
        pipeline.stop()
    assert not pipeline.running
    assert list(pipeline.mjpeg_stream(wait_timeout=0.1)) == []


def test_pipeline_reports_unavailable_camera(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [], source=str(tmp_path / "no-such-file.avi"))
    pipeline.start()
    try:
        deadline = time.monotonic() + 3
        while pipeline.status.last_error is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not pipeline.status.camera_connected
        assert "Cannot open camera source" in (pipeline.status.last_error or "")
    finally:
        pipeline.stop()


def _wait_for(condition, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.02)
    return condition()


class FlakyCapture:
    """A camera whose driver throws on the first reads (as OpenCV does when out of memory)."""

    opened: list[str] = []

    def __init__(self, source) -> None:
        FlakyCapture.opened.append(str(source))
        self.reads = 0

    def isOpened(self) -> bool:
        return True

    def set(self, *_args) -> bool:
        return True

    def get(self, *_args) -> float:
        return 25.0

    def read(self):
        self.reads += 1
        if len(FlakyCapture.opened) == 1:  # the first connection always fails
            raise cv2.error("Insufficient memory")
        return True, blank_frame()

    def release(self) -> None:
        pass


def test_a_driver_error_reconnects_instead_of_stopping_the_camera(
    client, app, tmp_path, monkeypatch
) -> None:
    FlakyCapture.opened = []
    monkeypatch.setattr("app.cv.pipeline.cv2.VideoCapture", FlakyCapture)
    pipeline = make_pipeline(app, tmp_path, [], source="rtsp://viewer:s3cret@10.0.0.5/s1")
    pipeline.start()
    try:
        assert _wait_for(lambda: pipeline.status.frames_captured >= 3)
        assert len(FlakyCapture.opened) >= 2  # reconnected after the failed reads
        assert pipeline.status.camera_connected and pipeline.running
    finally:
        pipeline.stop()


def test_stream_passwords_never_reach_logs_or_errors(
    client, app, tmp_path, monkeypatch, caplog
) -> None:
    class Closed(FlakyCapture):
        def isOpened(self) -> bool:
            return False

    monkeypatch.setattr("app.cv.pipeline.cv2.VideoCapture", Closed)
    pipeline = make_pipeline(app, tmp_path, [], source="rtsp://viewer:s3cret@10.0.0.5/s1?token=abc")
    assert pipeline.display_source == "rtsp://viewer:***@10.0.0.5/s1?token=***"
    with caplog.at_level("INFO"):
        pipeline.start()
        try:
            assert _wait_for(lambda: pipeline.status.last_error is not None)
        finally:
            pipeline.stop()
    assert "***" in pipeline.status.last_error
    assert "s3cret" not in pipeline.status.last_error
    assert "s3cret" not in caplog.text and "abc" not in caplog.text


def test_live_figures_drop_to_zero_when_frames_stop(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [])
    status = pipeline.status
    status.fps, status.capture_fps, status.people = 24.0, 25.0, 3
    status.last_frame_at = time.monotonic() - 10
    pipeline._clear_stale_figures()
    assert (status.fps, status.capture_fps, status.people) == (0.0, 0.0, 0)
    status.fps, status.last_frame_at = 24.0, time.monotonic()
    pipeline._clear_stale_figures()  # a recent frame: unchanged
    assert status.fps == 24.0


def test_video_file_loops_and_is_played_in_real_time(client, app, tmp_path) -> None:
    video = tmp_path / "short.avi"
    _write_test_video(video, frames=5, fps=50)
    pipeline = make_pipeline(app, tmp_path, [], source=str(video))
    pipeline.start()
    try:
        assert _wait_for(lambda: pipeline.status.frames_captured >= 15)  # 3 times round
        assert pipeline.status.camera_connected
        assert 25 < pipeline.status.capture_fps < 75  # paced at the file's 50 fps
    finally:
        pipeline.stop()


def test_slow_processing_drops_stale_frames_instead_of_lagging(client, app, tmp_path) -> None:
    video = tmp_path / "busy.avi"
    _write_test_video(video, frames=30, fps=50)
    # Each frame takes 100 ms to analyse while the camera delivers one every 20 ms.
    pipeline = make_pipeline(app, tmp_path, [], source=str(video), detector=StubDetector([], 0.1))
    pipeline.start()
    try:
        assert _wait_for(lambda: pipeline.status.frames_processed >= 5)
        status = pipeline.status
        assert status.frames_dropped >= 2 * status.frames_processed
        # Always the newest frame: latency stays near one processing step, not a backlog.
        assert 0 < status.latency_ms < 400
        assert status.fps > 0
    finally:
        pipeline.stop()


def test_events_are_recorded_in_the_background(client, app, db: Session, tmp_path) -> None:
    video = tmp_path / "event.avi"
    _write_test_video(video, frames=10, fps=25)
    pipeline = make_pipeline(
        app, tmp_path, [(100, 100, 200, 300, 0.9, MALE_VIOLATION)], source=str(video)
    )
    pipeline.start()
    try:
        assert _wait_for(lambda: pipeline.status.frames_processed >= 3)
    finally:
        pipeline.stop()  # waits for events already raised to be written
    (row,) = db.query(Violation).all()  # one event: the cooldown suppresses repeats
    assert row.type == "uniform"
    assert (tmp_path / "snaps" / row.snapshot_path.removeprefix("violations/")).is_file()


def test_live_status_without_pipeline(client) -> None:
    response = client.get("/api/v1/video_feed/status")
    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["running"] is False


def test_live_status_reports_pipeline_metrics(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [])
    status = pipeline.status
    status.engine, status.fps, status.capture_fps = "openvino · GPU", 29.94, 30.02
    status.inference_ms, status.latency_ms = 14.26, 38.81
    status.frames_processed, status.frames_dropped = 1200, 7
    status.camera_connected = status.running = True
    app.state.cameras = SimpleNamespace(enabled=True, primary=lambda: pipeline)
    try:
        body = client.get("/api/v1/video_feed/status").json()
    finally:
        app.state.cameras = None
    assert body == {
        "enabled": True,
        "running": True,
        "camera_id": "test-cam",
        "camera_connected": True,
        "model_loaded": True,
        "engine": "openvino · GPU",
        "fps": 29.9,
        "capture_fps": 30.0,
        "inference_ms": 14.3,
        "latency_ms": 38.8,
        "frames_processed": 1200,
        "frames_dropped": 7,
        "detector": "3 policy classes",
        "recognizer": None,
        "recognition": "detector",
        "recognition_ms": 0.0,
        "people": 0,
        "error": None,
    }
