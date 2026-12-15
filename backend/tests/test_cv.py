from __future__ import annotations

import re
import time
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.cv.classes import MODEL_CLASS_NAMES, interpret
from app.cv.detector import Detection, PersonDetector
from app.cv.pipeline import VideoPipeline, snapshot_filename
from app.cv.proximity import GenderProximityAnalyzer, center_distance
from app.cv.tracker import CentroidTracker
from app.models import Violation
from tests.conftest import MODEL_PATH, requires_model


# --------------------------------------------------------------------------- classes
def test_model_has_seven_classes() -> None:
    assert len(MODEL_CLASS_NAMES) == 7


@pytest.mark.parametrize(
    ("class_id", "gender", "compliant"),
    [(4, "Male", True), (5, "Male", False), (6, "Female", True)],
)
def test_policy_classes(class_id: int, gender: str, compliant: bool) -> None:
    meaning = interpret(class_id)
    assert (meaning.gender, meaning.compliant) == (gender, compliant)


@pytest.mark.parametrize("class_id", [0, 1, 2, 3, 42])
def test_garment_and_unknown_classes_are_neutral(class_id: int) -> None:
    meaning = interpret(class_id)
    assert meaning.gender is None
    assert meaning.compliant is True


# --------------------------------------------------------------------------- tracker
def test_tracker_keeps_identity_across_frames() -> None:
    tracker = CentroidTracker(max_disappeared=2, max_distance=50)
    first = tracker.update([(0, 0, 10, 10, 0.9, 4), (100, 100, 120, 120, 0.8, 6)])
    assert [t["track_id"] for t in first] == [1, 2]
    moved = tracker.update([(103, 102, 123, 122, 0.8, 6), (2, 1, 12, 11, 0.9, 4)])
    assert {t["track_id"]: t["box"] for t in moved} == {
        1: (2, 1, 12, 11),
        2: (103, 102, 123, 122),
    }


def test_tracker_deregisters_after_disappearing() -> None:
    tracker = CentroidTracker(max_disappeared=1, max_distance=50)
    tracker.update([(0, 0, 10, 10, 0.9, 4)])
    assert tracker.update([]) == []  # missing once: hidden but still tracked
    assert 1 in tracker.objects
    tracker.update([])  # missing twice: removed
    assert tracker.objects == {}
    assert tracker.update([(0, 0, 10, 10, 0.9, 4)])[0]["track_id"] == 2


def test_tracker_registers_far_detections_as_new() -> None:
    tracker = CentroidTracker(max_distance=20)
    tracker.update([(0, 0, 10, 10, 0.9, 4)])
    result = tracker.update([(300, 300, 310, 310, 0.9, 4)])
    assert [t["track_id"] for t in result] == [2]


# --------------------------------------------------------------------------- proximity
def test_center_distance() -> None:
    assert center_distance((0, 0, 10, 10), (30, 40, 40, 50)) == pytest.approx(50.0)


def test_proximity_flags_only_close_mixed_pairs() -> None:
    analyzer = GenderProximityAnalyzer(proximity_threshold_pixels=100)
    people = [
        {"track_id": 1, "box": (0, 0, 10, 10), "gender": "Male"},
        {"track_id": 2, "box": (20, 0, 30, 10), "gender": "Female"},
        {"track_id": 3, "box": (40, 0, 50, 10), "gender": "Male"},
        {"track_id": 4, "box": (500, 500, 510, 510), "gender": "Female"},
        {"track_id": 5, "box": (5, 5, 15, 15), "gender": None},
    ]
    assert sorted(f["track_ids"] for f in analyzer.analyze(people)) == [(1, 2), (2, 3)]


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


@requires_model
def test_detector_loads_real_model(caplog: pytest.LogCaptureFixture) -> None:
    detector = PersonDetector(MODEL_PATH)
    assert detector.loaded
    assert detector.detect(np.zeros((480, 640, 3), np.uint8)) == []
    assert "class names are configured" not in caplog.text  # 7 outputs == 7 names


# --------------------------------------------------------------------------- pipeline
class StubDetector:
    """Returns a fixed list of detections for every frame."""

    loaded = True

    def __init__(self, detections: list[Detection]) -> None:
        self.detections = detections

    def detect(self, frame: np.ndarray) -> list[Detection]:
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
        "proximity_threshold_px": 150,
        "cooldown_seconds": 60,
        "reconnect_seconds": 0.1,
    }
    options.update(kwargs)
    return VideoPipeline(**options)


def blank_frame() -> np.ndarray:
    return np.zeros((480, 640, 3), np.uint8)


def test_process_frame_raises_uniform_event_once_per_cooldown(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.9, 5)])  # Male_Violation
    _, events = pipeline.process_frame(blank_frame())
    assert [e.type.value for e in events] == ["uniform"]
    assert "Uniform Violation" in events[0].details
    _, repeat = pipeline.process_frame(blank_frame())
    assert repeat == []  # same track inside the cooldown window


def test_process_frame_raises_proximity_event(client, app, tmp_path) -> None:
    pipeline = make_pipeline(
        app, tmp_path, [(100, 100, 200, 300, 0.9, 4), (180, 100, 280, 300, 0.9, 6)]
    )
    annotated, events = pipeline.process_frame(blank_frame())
    assert [e.type.value for e in events] == ["proximity"]
    assert annotated.any()  # overlays were drawn


def test_garment_classes_raise_no_events(client, app, tmp_path) -> None:
    pipeline = make_pipeline(
        app, tmp_path, [(100, 100, 200, 300, 0.9, 2), (150, 100, 250, 300, 0.9, 6)]
    )
    _, events = pipeline.process_frame(blank_frame())
    assert events == []


def test_record_writes_snapshot_and_row(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.9, 5)])
    _, events = pipeline.process_frame(blank_frame())
    pipeline._record(events[0])

    (row,) = db.query(Violation).all()
    assert row.type == "uniform"
    assert row.camera_id == "test-cam"
    assert row.status == "pending"
    assert row.snapshot_path.startswith("violations/")  # relative to the media directory
    filename = row.snapshot_path.removeprefix("violations/")
    assert (tmp_path / "snaps" / filename).is_file()


def _write_test_video(path: Path, frames: int = 15) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (320, 240))
    for i in range(frames):
        frame = np.full((240, 320, 3), i * 10, np.uint8)
        writer.write(frame)
    writer.release()


def test_pipeline_thread_streams_frames_from_video_source(client, app, tmp_path) -> None:
    video = tmp_path / "clip.avi"
    _write_test_video(video)
    pipeline = make_pipeline(app, tmp_path, [], source=str(video))
    pipeline.start()
    try:
        chunk = next(pipeline.mjpeg_stream(wait_timeout=2.0))
        assert chunk.startswith(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8")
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
