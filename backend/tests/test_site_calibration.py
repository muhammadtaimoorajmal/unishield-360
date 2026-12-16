"""Site calibration: zones, per-camera rules, distance correction and event evidence."""

from __future__ import annotations

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cv.proximity import CameraModel, GenderMixingAnalyzer, moving_together
from app.cv.taxonomy import Gender
from app.cv.zones import Zone, ZoneMap, feet_point, point_in_polygon
from app.models import Violation
from app.schemas.violation import ViolationRead
from tests.test_cv import FEMALE, MALE_OK, MALE_VIOLATION, _run, make_pipeline

SQUARE = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
LEFT_HALF = ((0.0, 0.0), (0.3, 0.0), (0.3, 1.0), (0.0, 1.0))
#: A man and a woman side by side, about 0.5 m apart (feet at x = 0.23 and 0.36). The
#: custom model's boxes are extended upwards, to (x1, 10, x2, 300).
COUPLE = [(100, 100, 200, 300, 0.9, MALE_OK), (180, 100, 280, 300, 0.7, FEMALE)]


# --------------------------------------------------------------------------- geometry
@pytest.mark.parametrize(
    ("point", "inside"),
    [
        ((0.5, 0.5), True),
        ((1.5, 0.5), False),
        ((0.0, 0.5), True),  # on an edge
        ((1.0, 1.0), True),  # on a corner
        ((-0.01, 0.5), False),
    ],
)
def test_point_in_polygon(point: tuple[float, float], inside: bool) -> None:
    assert point_in_polygon(point, SQUARE) is inside


def test_point_in_concave_polygon() -> None:
    # An L shape: the notch at the top right is outside.
    shape = ((0, 0), (0.5, 0), (0.5, 0.5), (1, 0.5), (1, 1), (0, 1))
    assert point_in_polygon((0.25, 0.25), shape)
    assert not point_in_polygon((0.75, 0.25), shape)
    assert point_in_polygon((0.75, 0.75), shape)


def test_feet_point_is_the_bottom_middle_of_the_box() -> None:
    assert feet_point((100, 100, 200, 300), 640, 480) == pytest.approx((0.234375, 0.625))


def test_zone_map_rules() -> None:
    box = (100, 100, 200, 300)  # feet at (0.23, 0.63)
    assert ZoneMap().covers(box, 640, 480)  # no zones: everything is watched
    assert ZoneMap([Zone("left", "watch", LEFT_HALF)]).covers(box, 640, 480)
    assert not ZoneMap([Zone("all", "watch", SQUARE), Zone("desk", "ignore", LEFT_HALF)]).covers(
        box, 640, 480
    )
    right = ((0.5, 0), (1, 0), (1, 1), (0.5, 1))
    assert not ZoneMap([Zone("right", "watch", right)]).covers(box, 640, 480)
    # Only ignore zones: everything else is watched.
    assert ZoneMap([Zone("right", "ignore", right)]).covers(box, 640, 480)


def test_zones_load_from_stored_json() -> None:
    zones = ZoneMap([{"name": "Path", "kind": "watch", "points": [[0, 0], [1, 0], [1, 1]]}])
    assert zones.zones == [Zone("Path", "watch", ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0)))]


def test_distance_scale_corrects_every_distance() -> None:
    a, b = (100, 100, 200, 300), (300, 100, 400, 300)
    plain = CameraModel(640, 480).distance(a, b)
    assert CameraModel(640, 480, scale=0.5).distance(a, b) == pytest.approx(plain / 2)


@pytest.mark.parametrize(
    ("start", "now", "together"),
    [
        (((0, 5), (1, 5)), ((0, 4), (1, 4)), True),  # both walked 1 m towards the camera
        (((0, 5), (1, 5)), ((0.2, 4), (1.1, 4.1)), True),  # roughly the same way
        (((0, 5), (1, 5)), ((0, 5), (1, 5)), False),  # standing still
        (((0, 5), (1, 5)), ((0, 4), (1, 5)), False),  # only one of them moved
        (((0, 5), (1, 5)), ((0, 4), (1, 6)), False),  # opposite directions: passing
        (((0, 5), (1, 5)), ((0, 4), (1, 1)), False),  # same way, very different speeds
    ],
)
def test_moving_together(start, now, together: bool) -> None:
    assert moving_together(start, now) is together


def test_mixing_pairs_report_walking_together() -> None:
    camera = CameraModel(640, 480)
    analyzer = GenderMixingAnalyzer(distance_m=5.0, min_seconds=1.0)

    def couple(shift: int) -> list[dict]:
        # Both people grow taller together: they walk side by side towards the camera.
        top = 100 - shift
        return [
            {"track_id": 1, "box": (100, top, 200, 300 + shift), "gender": Gender.MALE},
            {"track_id": 2, "box": (220, top, 320, 300 + shift), "gender": Gender.FEMALE},
        ]

    new = []
    for i in range(12):
        _, flagged = analyzer.update(couple(i * 5), camera, i * 0.1)
        new += flagged
    assert len(new) == 1 and new[0]["together"] is True

    still = GenderMixingAnalyzer(distance_m=5.0, min_seconds=1.0)
    new = []
    for i in range(12):
        _, flagged = still.update(couple(0), camera, i * 0.1)
        new += flagged
    assert len(new) == 1 and new[0]["together"] is False


# --------------------------------------------------------------------------- pipeline
def test_people_outside_the_watch_zone_are_not_checked(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, COUPLE, zones=[Zone("left", "watch", LEFT_HALF)])
    assert _run(pipeline, 20) == []  # the woman stands outside: no pair
    assert pipeline.evidence.gender(2) is None  # and she is never looked at
    assert pipeline.status.people == 1


def test_people_in_an_ignore_zone_are_not_checked(client, app, tmp_path) -> None:
    detections = [(100, 100, 200, 300, 0.9, MALE_VIOLATION)]
    pipeline = make_pipeline(
        app, tmp_path, detections, zones=[{"name": "Desk", "kind": "ignore", "points": LEFT_HALF}]
    )
    assert _run(pipeline, 20) == []


def test_rules_and_zones_change_while_the_camera_runs(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, COUPLE)
    # Corrected distances double the 0.5 m gap: beyond a 0.6 m limit.
    pipeline.configure(mixing_distance_m=0.6, distance_scale=2.0)
    assert _run(pipeline, 20) == []
    pipeline.configure(distance_scale=1.0)
    assert [e.type.value for e in _run(pipeline, 20, start=2.0)] == ["proximity"]

    pipeline.configure(mixing_enabled=False, zones=[Zone("left", "watch", LEFT_HALF)])
    assert pipeline.zones.watch and not pipeline.mixing_enabled
    pipeline.configure(camera_hfov_deg=90.0, uniform_enabled=False)
    assert (pipeline.camera_hfov_deg, pipeline.uniform_enabled) == (90.0, False)


def test_mixing_event_carries_facts_and_both_people(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, COUPLE)
    (event,) = _run(pipeline, 13)
    assert event.facts["rule"] == "mixing"
    assert event.facts["seconds"] == pytest.approx(1.0)
    assert 0 < event.facts["distance_m"] < 5
    assert event.facts["together"] is False  # standing side by side
    assert event.facts["people"] == [{"role": "man", "track": 1}, {"role": "woman", "track": 2}]
    assert [(role, track) for role, track, _ in event.crops] == [("man", 1), ("woman", 2)]
    # Crops come from the full picture: the person plus a margin (cut at the top).
    assert event.crops[0][2].shape == (334, 124, 3)


def test_record_saves_a_close_up_of_each_person(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, COUPLE)
    (event,) = _run(pipeline, 13)
    pipeline._record(event)

    (row,) = db.query(Violation).all()
    stem = row.snapshot_path.removeprefix("violations/").removesuffix(".jpg")
    assert row.facts["people"] == [
        {"role": "man", "track": 1, "crop": f"violations/{stem}_man.jpg"},
        {"role": "woman", "track": 2, "crop": f"violations/{stem}_woman.jpg"},
    ]
    assert (tmp_path / "snaps" / f"{stem}_man.jpg").is_file()
    assert (tmp_path / "snaps" / f"{stem}_woman.jpg").is_file()
    assert "crop" not in event.facts["people"][0]  # the event itself is left as it was

    read = ViolationRead.model_validate(row)
    assert read.facts is not None and read.facts.rule == "mixing"
    assert read.facts.people[1].crop_url == f"/api/v1/media/violations/{stem}_woman.jpg"


def test_uniform_event_facts(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [(100, 100, 200, 300, 0.9, MALE_VIOLATION)])
    (event,) = _run(pipeline, 3)
    assert event.facts == {"rule": "uniform", "people": [{"role": "man", "track": 1}]}
    pipeline._record(event)
    (row,) = db.query(Violation).all()
    assert row.facts["people"][0]["crop"].endswith("_man.jpg")


def test_violations_api_returns_facts(client: TestClient, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, COUPLE, snapshot_dir=app.state.settings.violations_dir)
    pipeline._record(_run(pipeline, 13)[0])
    (body,) = client.get("/api/v1/violations").json()
    assert body["facts"]["rule"] == "mixing"
    assert [p["role"] for p in body["facts"]["people"]] == ["man", "woman"]
    crop_url = body["facts"]["people"][0]["crop_url"]
    image = client.get(crop_url)
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"


def test_older_events_without_facts_still_read(db: Session) -> None:
    row = Violation(type="uniform", camera_id="cam", details="Old event", facts=None)
    db.add(row)
    db.commit()
    assert ViolationRead.model_validate(row).facts is None


def test_still_picture_has_no_overlays(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, [], mirror=True)
    assert pipeline.still_jpeg() is None  # no picture yet
    frame = np.zeros((960, 1280, 3), np.uint8)
    frame[:, :640] = 255  # left half white
    pipeline._latest = (1, frame, 0.0)
    image = cv2.imdecode(np.frombuffer(pipeline.still_jpeg(), np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (480, 640, 3)  # resized like the analysed video
    assert image[:, 400:].mean() > 240 and image[:, :240].mean() < 15  # and mirrored
