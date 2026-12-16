"""Evidence pipeline: clips, merged repeats, retention and serving clips (Module 15)."""

from __future__ import annotations

import os
import time
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.cv.clips import CLIP_FPS, Clip, ClipBuffer, clip_encoder_available, write_clip
from app.cv.incidents import IncidentBook, Subject
from app.cv.pipeline import PolicyEvent
from app.cv.policy import PolicyConfig
from app.db.base import utcnow
from app.models import AuditEvent, Violation, ViolationStatus, ViolationType
from app.models.enums import Role
from app.schemas.violation import ViolationRead
from app.services.evidence import (
    EVIDENCE_NAME,
    EvidenceJanitor,
    evidence_paths,
    storage_usage,
    sweep,
)
from tests.test_cv import MALE_VIOLATION, _run, blank_frame, make_pipeline

MAN = [(100, 100, 200, 300, 0.9, MALE_VIOLATION)]


def unit(*values: float) -> np.ndarray:
    vector = np.array(values, np.float32)
    return vector / np.linalg.norm(vector)


def jpeg(value: int = 0, size: tuple[int, int] = (64, 48)) -> bytes:
    image = np.full((size[1], size[0], 3), value, np.uint8)
    return cv2.imencode(".jpg", image)[1].tobytes()


# --------------------------------------------------------------------------- incidents
def test_same_track_repeats_within_the_window() -> None:
    book = IncidentBook(window_seconds=300)
    assert book.observe("a", "uniform", [Subject("man", 1)], now=0) is None
    assert book.observe("b", "uniform", [Subject("man", 1)], now=60) == "a"
    assert book.observe("c", "uniform", [Subject("man", 1)], now=359) == "a"  # 299 s after 60
    assert book.observe("d", "uniform", [Subject("man", 1)], now=700) is None  # window over
    assert book.observe("e", "uniform", [Subject("man", 2)], now=701) is None  # someone else


def test_merging_can_be_switched_off_and_rules_never_mix() -> None:
    book = IncidentBook(window_seconds=0)
    assert book.observe("a", "uniform", [Subject("man", 1)], now=0) is None
    assert book.observe("b", "uniform", [Subject("man", 1)], now=1) is None
    book = IncidentBook()
    book.observe("a", "uniform", [Subject("man", 1)], now=0)
    pair = [Subject("man", 1), Subject("woman", 2)]
    assert book.observe("b", "mixing", pair, now=1) is None  # another rule: a new event


def test_a_pair_repeats_only_with_both_people() -> None:
    book = IncidentBook()
    book.observe("a", "mixing", [Subject("man", 1), Subject("woman", 2)], now=0)
    assert book.observe("b", "mixing", [Subject("man", 1), Subject("woman", 3)], now=5) is None
    assert book.observe("c", "mixing", [Subject("man", 1), Subject("woman", 2)], now=9) == "a"


def test_a_vanished_person_is_recognised_again_by_appearance() -> None:
    look = unit(1, 0.05, 0)
    book = IncidentBook()
    book.update([1], now=0)
    book.observe("a", "uniform", [Subject("man", 1, look)], now=0)
    book.update([1], now=4)
    book.update([], now=5)  # track 1 is lost (hidden behind someone)
    book.update([7], now=10)
    assert book.observe("b", "uniform", [Subject("man", 7, unit(1, 0.06, 0))], now=10) == "a"
    # Track 7 now belongs to the incident: its repeats match without appearance.
    assert book.observe("c", "uniform", [Subject("man", 7)], now=70) == "a"


def test_people_in_view_together_are_never_merged() -> None:
    look = unit(1, 0, 0)
    book = IncidentBook()
    book.update([1, 2], now=0)
    book.observe("a", "uniform", [Subject("man", 1, look)], now=0)
    # An identical-looking man while the first is still in view: someone else.
    assert book.observe("b", "uniform", [Subject("man", 2, look)], now=1) is None


def test_reidentification_needs_a_recent_disappearance_and_a_close_look() -> None:
    look = unit(1, 0, 0)
    book = IncidentBook(reidentify_seconds=20)
    book.update([1], now=0)
    book.observe("a", "uniform", [Subject("man", 1, look)], now=0)
    book.update([], now=1)
    # Gone for longer than 20 s: a new event, even looking the same.
    assert book.observe("b", "uniform", [Subject("man", 5, look)], now=30) is None
    book = IncidentBook()
    book.update([1], now=0)
    book.observe("a", "uniform", [Subject("man", 1, look)], now=0)
    book.update([], now=1)
    different = unit(1, 0.6, 0)  # similarity about 0.86
    assert book.observe("b", "uniform", [Subject("man", 5, different)], now=3) is None
    assert book.observe("c", "uniform", [Subject("man", 6)], now=4) is None  # never seen


def test_incident_book_forgets_the_oldest_beyond_its_limit() -> None:
    book = IncidentBook(max_open=3)
    for track in range(5):
        book.observe(f"k{track}", "uniform", [Subject("man", track)], now=track)
    assert len(book) == 3
    assert book.observe("x", "uniform", [Subject("man", 0)], now=6) is None
    book.clear()
    assert len(book) == 0


# --------------------------------------------------------------------------- clips
def test_clip_buffer_keeps_a_lead_in_and_finishes_after_the_event() -> None:
    buffer = ClipBuffer(pre_seconds=1.0, post_seconds=1.0, fps=10)
    for i in range(30):  # 3 s of video at 30 fps: only 10 fps are kept
        assert buffer.add(jpeg(i), i / 30) == []
    assert buffer.start("event", at=1.0)
    finished = []
    t = 1.0
    while not finished:
        t += 1 / 30
        finished = buffer.add(jpeg(1), t)
    (clip,) = finished
    assert clip.key == "event"
    assert 1.9 <= clip.seconds <= 2.1  # one second before and one after
    assert 18 <= len(clip.frames) <= 22
    assert clip.fps == pytest.approx(10, abs=0.6)
    assert buffer.active == 0


def test_clip_buffer_limits_open_clips_and_flushes_them() -> None:
    buffer = ClipBuffer(pre_seconds=1, post_seconds=5, max_active=2)
    buffer.add(jpeg(), 0.0)
    assert buffer.start("a", 0.0) and buffer.start("b", 0.0)
    assert not buffer.start("c", 0.0)  # its event keeps the snapshot only
    buffer.add(jpeg(), 0.5)
    flushed = buffer.flush()
    assert [c.key for c in flushed] == ["a", "b"]
    assert all(len(c.frames) == 2 for c in flushed)
    assert buffer.active == 0


def test_clip_lead_in_skips_frames_from_before_a_stall() -> None:
    buffer = ClipBuffer(pre_seconds=2, post_seconds=1)
    buffer.add(jpeg(), 0.0)
    assert buffer.start("late", at=50.0)  # the camera delivered nothing for 50 s
    (clip,) = buffer.flush() or [Clip("late")]
    assert clip.frames == []


def test_clip_frame_rate_follows_a_slow_camera() -> None:
    clip = Clip("k", [(i * 0.25, b"") for i in range(9)])  # 4 fps for 2 s
    assert clip.fps == pytest.approx(4)
    assert Clip("k").fps == CLIP_FPS and Clip("k", [(0, b"")]).seconds == 0


def test_write_clip_produces_a_playable_webm(tmp_path: Path) -> None:
    frames = [jpeg(i * 20, (161, 121)) for i in range(8)]  # odd size: made even
    frames.insert(3, jpeg(0, (320, 240)))  # another size: scaled
    frames.insert(5, b"not a jpeg")  # unreadable frames are skipped
    path = tmp_path / "event.webm"
    assert write_clip(path, frames, fps=10)
    capture = cv2.VideoCapture(str(path))
    count = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        assert frame.shape[:2] == (120, 160)
        count += 1
    capture.release()
    assert count == 9
    assert path.read_bytes()[:4] == b"\x1a\x45\xdf\xa3"  # Matroska/WebM signature
    assert not list(tmp_path.glob("*.partial.webm"))


def test_write_clip_rejects_frames_it_cannot_read(tmp_path: Path) -> None:
    assert not write_clip(tmp_path / "x.webm", [b"garbage"])
    assert not write_clip(tmp_path / "y.webm", [])
    assert list(tmp_path.iterdir()) == []


def test_this_server_can_write_clips() -> None:
    assert clip_encoder_available()


# --------------------------------------------------------------------------- recording
def test_repeats_of_a_man_out_of_uniform_become_one_event(
    client, app, db: Session, tmp_path
) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN, cooldown_seconds=60)
    (first,) = _run(pipeline, 3)
    assert first.repeat_of is None
    pipeline._record(first)
    (again,) = _run(pipeline, 1, start=61.0)  # after the cooldown, the same track
    assert again.repeat_of == first.key
    pipeline._record(again)
    (row,) = db.query(Violation).all()
    db.refresh(row)
    assert row.occurrences == 2
    assert row.last_seen_at is not None and row.last_seen_at >= row.timestamp
    assert len(list((tmp_path / "snaps").glob("*.jpg"))) == 2  # snapshot + close-up only


def test_a_repeat_after_review_starts_a_new_event(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN, cooldown_seconds=60)
    (first,) = _run(pipeline, 3)
    pipeline._record(first)
    row = db.query(Violation).one()
    row.status = ViolationStatus.CONFIRMED.value
    db.commit()
    (second,) = _run(pipeline, 1, start=61.0)
    pipeline._record(second)  # the confirmed event is closed: a new event
    (third,) = _run(pipeline, 1, start=122.0)
    pipeline._record(third)  # ...which takes the repeats that follow
    db.expire_all()
    rows = db.query(Violation).order_by(Violation.id).all()
    assert [(r.status, r.occurrences) for r in rows] == [("confirmed", 1), ("pending", 2)]
    assert rows[1].snapshot_path is not None


def test_merging_off_records_every_event(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN, cooldown_seconds=60, merge_seconds=0)
    for event in _run(pipeline, 3) + _run(pipeline, 1, start=61.0):
        assert event.repeat_of is None
        pipeline._record(event)
    assert db.query(Violation).count() == 2


def test_merge_window_and_clips_change_live(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN)
    pipeline.configure(merge_seconds=30, clips_enabled=False)
    assert pipeline.incidents.window_seconds == 30 and not pipeline.clips_enabled


def test_an_event_is_kept_when_its_snapshot_cannot_be_written(
    client, app, db: Session, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN)
    (event,) = _run(pipeline, 3)
    monkeypatch.setattr("app.cv.pipeline.cv2.imwrite", lambda *a, **k: False)  # disk full
    pipeline._record(event)
    row = db.query(Violation).one()
    assert row.snapshot_path is None and row.type == "uniform"
    assert "crop" not in row.facts["people"][0]


def test_a_clip_is_saved_next_to_its_event(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN)
    (event,) = _run(pipeline, 3)
    pipeline._record(event)
    clip = Clip(event.key, [(i / 10, jpeg(i * 10, (160, 120))) for i in range(20)])
    pipeline._save_clip(clip)
    row = db.query(Violation).one()
    db.refresh(row)
    stem = row.snapshot_path.removeprefix("violations/").removesuffix(".jpg")
    assert row.clip_path == f"violations/{stem}.webm"
    assert (tmp_path / "snaps" / f"{stem}.webm").stat().st_size > 0
    read = ViolationRead.model_validate(row)
    assert read.clip_url == f"/api/v1/media/violations/{stem}.webm"
    assert read.occurrences == 1 and read.evidence_deleted_at is None


def test_clips_pause_when_the_disk_is_nearly_full(
    client, app, db: Session, tmp_path, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN, min_free_bytes=10**12)
    (event,) = _run(pipeline, 3)
    pipeline._record(event)
    pipeline._save_clip(Clip(event.key, [(0, jpeg()), (0.1, jpeg())]))
    pipeline._save_clip(Clip(event.key, [(0, jpeg()), (0.1, jpeg())]))
    assert db.query(Violation).one().clip_path is None
    assert not list((tmp_path / "snaps").glob("*.webm"))
    assert sum("clips are paused" in r.message for r in caplog.records) == 1  # not every time


def test_a_clip_for_an_unknown_or_deleted_event_is_dropped(
    client, app, db: Session, tmp_path
) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN)
    pipeline._save_clip(Clip("never-recorded", [(0, jpeg()), (0.1, jpeg())]))
    (event,) = _run(pipeline, 3)
    pipeline._record(event)
    row = db.query(Violation).one()
    row.evidence_deleted_at = utcnow()
    db.commit()
    pipeline._save_clip(Clip(event.key, [(0, jpeg()), (0.1, jpeg())]))
    assert not list((tmp_path / "snaps").glob("*.webm"))


def test_running_pipeline_records_an_event_with_its_clip(
    client, app, db: Session, tmp_path
) -> None:
    video = tmp_path / "event.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 25, (320, 240))
    for i in range(25):
        writer.write(np.full((240, 320, 3), (i * 10) % 256, np.uint8))
    writer.release()
    pipeline = make_pipeline(
        app, tmp_path, MAN, source=str(video), clip_pre_seconds=0.3, clip_post_seconds=0.5
    )
    pipeline.start()
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            row = db.query(Violation).first()
            done = row is not None and bool(row.clip_path)
            db.rollback()  # end the read, so SQLite lets the pipeline write
            if done:
                break
            time.sleep(0.1)
    finally:
        pipeline.stop()
    row = db.query(Violation).one()
    assert row.clip_path and (tmp_path / "snaps" / row.clip_path.split("/")[-1]).is_file()


def test_stopping_keeps_the_clips_collected_so_far(client, app, db: Session, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN, clip_post_seconds=60)
    (event,) = _run(pipeline, 3)
    pipeline._record(event)
    pipeline.clips.start(event.key, 0.0)
    for i in range(5):
        pipeline.clips.add(jpeg(i), i / 10)
    pipeline.stop()
    db.expire_all()
    assert db.query(Violation).one().clip_path.endswith(".webm")


def test_process_frame_marks_repeats(client, app, tmp_path) -> None:
    pipeline = make_pipeline(app, tmp_path, MAN, cooldown_seconds=1)
    (first,) = _run(pipeline, 3)
    events = _run(pipeline, 30, start=0.3)
    assert events and all(e.repeat_of == first.key for e in events)
    assert all(e.frame is not first.frame for e in events)
    assert len(events) == 3  # once a second after the cooldown, each one a repeat
    (later,) = pipeline.process_frame(blank_frame(), now=10.0)[1]
    assert later.repeat_of == first.key


# --------------------------------------------------------------------------- retention
def _event(db: Session, media: Path, *, age_days: float, status: str = "pending", **extra):
    stem = f"uniform_20260101_100000_{len(list(media.glob('violations/*'))):06d}_abcdef"
    for name in (f"{stem}.jpg", f"{stem}_man.jpg", f"{stem}.webm"):
        (media / "violations" / name).write_bytes(b"x" * 100)
    when = utcnow() - timedelta(days=age_days)
    row = Violation(
        type=ViolationType.UNIFORM.value,
        camera_id="cam",
        timestamp=when,
        status=status,
        snapshot_path=f"violations/{stem}.jpg",
        clip_path=f"violations/{stem}.webm",
        facts={
            "rule": "uniform",
            "people": [{"role": "man", "track": 1, "crop": f"violations/{stem}_man.jpg"}],
        },
        **extra,
    )
    db.add(row)
    db.commit()
    return row, stem


@pytest.fixture
def media(tmp_path: Path) -> Path:
    (tmp_path / "violations").mkdir()
    return tmp_path


def test_retention_deletes_old_evidence_and_keeps_the_event(
    client, db: Session, media: Path
) -> None:
    old, old_stem = _event(db, media, age_days=100)
    recent, recent_stem = _event(db, media, age_days=10)
    dismissed, dismissed_stem = _event(
        db, media, age_days=20, status="dismissed", reviewed_at=utcnow() - timedelta(days=8)
    )
    fresh_dismissal, _ = _event(
        db, media, age_days=20, status="dismissed", reviewed_at=utcnow() - timedelta(days=1)
    )
    seen_lately, _ = _event(db, media, age_days=100, last_seen_at=utcnow() - timedelta(days=5))

    result = sweep(db, media, media / "violations", PolicyConfig())  # 90 days, dismissed 7
    assert (result.events, result.files) == (2, 6)
    assert result.freed_bytes == 600
    db.expire_all()
    for row in (old, dismissed):
        assert row.evidence_deleted_at is not None
        assert row.snapshot_path is None and row.clip_path is None
        assert row.facts["people"] == [{"role": "man", "track": 1}]
    for row in (recent, fresh_dismissal, seen_lately):
        assert row.evidence_deleted_at is None and row.snapshot_path
    assert not (media / "violations" / f"{old_stem}.jpg").exists()
    assert not (media / "violations" / f"{dismissed_stem}_man.jpg").exists()
    assert (media / "violations" / f"{recent_stem}.webm").exists()
    assert db.query(Violation).count() == 5  # counts and history stay
    assert sweep(db, media, media / "violations", PolicyConfig()).events == 0  # done once


def test_shorter_retention_applies_to_every_status(client, db: Session, media: Path) -> None:
    confirmed, _ = _event(db, media, age_days=3, status="confirmed")
    policy = PolicyConfig(retention_days=2, dismissed_retention_days=0)
    assert sweep(db, media, media / "violations", policy).events == 1
    db.refresh(confirmed)
    assert confirmed.evidence_deleted_at is not None


def test_orphaned_files_are_deleted_only_when_safe(client, db: Session, media: Path) -> None:
    folder = media / "violations"
    _, kept_stem = _event(db, media, age_days=1)
    orphan = folder / "proximity_20260101_090000_000001_a1b2c3_woman.jpg"
    partial = folder / "uniform_20260101_090000_000002_a1b2c3.partial.webm"
    young = folder / "uniform_20260101_090000_000003_a1b2c3.jpg"
    foreign = folder / "family_photo.jpg"  # not named by UniShield: never touched
    for path in (orphan, partial, young, foreign):
        path.write_bytes(b"y" * 10)
    old = time.time() - 2 * 86400
    for path in (orphan, partial, foreign, *folder.glob(f"{kept_stem}*")):
        os.utime(path, (old, old))
    result = sweep(db, media, folder, PolicyConfig())
    assert result.events == 0 and result.files == 2
    assert not orphan.exists() and not partial.exists()
    assert young.exists() and foreign.exists()
    assert all(p.exists() for p in folder.glob(f"{kept_stem}*"))  # still referenced


def test_retention_never_deletes_outside_the_media_folder(
    client, db: Session, media: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("elsewhere") / "keep.jpg"
    outside.write_bytes(b"precious")
    row, _ = _event(db, media, age_days=400)
    row.snapshot_path = str(outside)
    row.clip_path = "../../keep.webm"
    db.commit()
    sweep(db, media, media / "violations", PolicyConfig())
    assert outside.read_bytes() == b"precious"


def test_evidence_names_and_paths() -> None:
    assert EVIDENCE_NAME.match("uniform_20261216_101500_123456_ab12cd.jpg")
    assert EVIDENCE_NAME.match("proximity_20261216_101500_123456_ab12cd_man.jpg")
    assert EVIDENCE_NAME.match("proximity_20261216_101500_123456_ab12cd.webm")
    assert not EVIDENCE_NAME.match("uniform_20261216.jpg")
    assert not EVIDENCE_NAME.match("uniform_20261216_101500_123456_ab12cd.png")
    facts = {"people": [{"crop": "/static/violations/c.jpg"}, {"role": "woman"}, "odd"]}
    assert evidence_paths("violations/a.jpg", None, facts) == [
        "violations/a.jpg",
        "violations/c.jpg",
    ]
    assert evidence_paths(None, "violations/b.webm", None) == ["violations/b.webm"]


def test_storage_usage(media: Path) -> None:
    (media / "violations" / "a.jpg").write_bytes(b"x" * 10)
    (media / "violations" / "b.webm").write_bytes(b"x" * 30)
    usage = storage_usage(media / "violations")
    assert (usage.files, usage.bytes) == (2, 40)
    assert usage.free_bytes and usage.total_bytes and usage.free_bytes <= usage.total_bytes
    missing = storage_usage(media / "not-yet")
    assert (missing.files, missing.bytes) == (0, 0)


def test_janitor_runs_in_the_background_and_on_request(client, app, db: Session) -> None:
    settings = app.state.settings
    settings.violations_dir.mkdir(parents=True, exist_ok=True)
    _event(db, settings.media_dir, age_days=500)
    janitor = EvidenceJanitor(
        settings, app.state.session_factory, lambda _db: PolicyConfig(), first_delay=0
    )
    janitor.start()
    try:
        deadline = time.monotonic() + 5
        while janitor.last is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert janitor.last is not None and janitor.last.events == 1
        janitor.wake()
    finally:
        janitor.stop()
    assert janitor.run_once().events == 0


# --------------------------------------------------------------------------- API
def test_policy_reports_evidence_settings_and_storage(client_as) -> None:
    body = client_as(Role.SECURITY).get("/api/v1/policy").json()
    assert body["clips_enabled"] is True
    assert (body["merge_minutes"], body["retention_days"], body["dismissed_retention_days"]) == (
        5,
        90,
        7,
    )
    evidence = body["evidence"]
    assert evidence["clips_available"] is True and evidence["clips_paused"] is False
    assert evidence["files"] == 0 and evidence["free_bytes"] > 0
    assert evidence["last_cleanup_at"] is None


def test_policy_says_when_clips_are_paused_for_disk_space(client_as, app: FastAPI) -> None:
    app.state.settings.evidence_min_free_mb = 10**9  # more than any disk has
    body = client_as(Role.ADMIN).get("/api/v1/policy").json()
    assert body["evidence"]["clips_paused"] is True


def test_admin_changes_evidence_settings(
    client_as, app: FastAPI, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    woken = []
    monkeypatch.setattr(app.state.evidence, "wake", lambda: woken.append(1))
    admin = client_as(Role.ADMIN)
    response = admin.patch(
        "/api/v1/policy",
        json={"clips_enabled": False, "merge_minutes": 0, "retention_days": 30},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["clips_enabled"], body["merge_minutes"], body["retention_days"]) == (False, 0, 30)
    assert woken == [1]  # shorter retention is applied now
    event = db.query(AuditEvent).filter_by(action="policy_updated").one()
    assert event.details["changes"] == {
        "clips_enabled": [True, False],
        "merge_minutes": [5, 0],
        "retention_days": [90, 30],
    }
    admin.patch("/api/v1/policy", json={"clips_enabled": True})
    assert woken == [1]  # no retention change: no extra clean-up


@pytest.mark.parametrize(
    "payload",
    [
        {"merge_minutes": 61},
        {"merge_minutes": -1},
        {"retention_days": 0},
        {"retention_days": 3651},
        {"dismissed_retention_days": -1},
        {"clips_enabled": "sometimes"},
    ],
)
def test_invalid_evidence_settings_are_rejected(client_as, payload) -> None:
    assert client_as(Role.ADMIN).patch("/api/v1/policy", json=payload).status_code == 422


def test_only_admins_change_evidence_settings(client_as) -> None:
    response = client_as(Role.SECURITY).patch("/api/v1/policy", json={"retention_days": 1})
    assert response.status_code == 403


def test_violations_list_carries_repeats_and_clip(client: TestClient, db: Session) -> None:
    db.add(
        Violation(
            type="uniform",
            camera_id="cam",
            clip_path="violations/x.webm",
            occurrences=3,
            last_seen_at=utcnow(),
        )
    )
    db.commit()
    (body,) = client.get("/api/v1/violations").json()
    assert body["occurrences"] == 3 and body["last_seen_at"]
    assert body["clip_url"] == "/api/v1/media/violations/x.webm"
    assert body["evidence_deleted_at"] is None


def test_clips_are_served_as_video_with_seeking(client: TestClient, app: FastAPI) -> None:
    folder = app.state.settings.violations_dir
    folder.mkdir(parents=True, exist_ok=True)
    data = bytes(range(256)) * 8
    (folder / "clip.webm").write_bytes(data)
    whole = client.get("/api/v1/media/violations/clip.webm")
    assert whole.status_code == 200
    assert whole.headers["content-type"] == "video/webm"
    assert whole.headers["accept-ranges"] == "bytes"
    assert whole.headers["x-content-type-options"] == "nosniff"
    part = client.get("/api/v1/media/violations/clip.webm", headers={"Range": "bytes=100-199"})
    assert part.status_code == 206 and part.content == data[100:200]
    assert part.headers["content-range"] == f"bytes 100-199/{len(data)}"


def test_clips_need_a_monitoring_role(client_as, app: FastAPI) -> None:
    folder = app.state.settings.violations_dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "clip.webm").write_bytes(b"webm")
    assert client_as(Role.STUDENT).get("/api/v1/media/violations/clip.webm").status_code == 403
    assert client_as(Role.FACULTY).get("/api/v1/media/violations/clip.webm").status_code == 403


def test_policy_event_keys_are_unique() -> None:
    frame = blank_frame()
    a = PolicyEvent(ViolationType.UNIFORM, "x", frame, 0.5)
    b = PolicyEvent(ViolationType.UNIFORM, "x", frame, 0.5)
    assert a.key != b.key and a.repeat_of is None
