"""Camera registry: services, the camera manager, the API and the start-up bootstrap."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.cv.manager import CameraConfig, CameraManager
from app.main import create_app
from app.models import AuditEvent, Camera, Role
from app.models.audit import AuditAction
from app.services.cameras import (
    bootstrap_camera,
    mask_source,
    slugify,
    source_kind,
    unmask_source,
)


# --------------------------------------------------------------------------- fakes
class FakePipeline:
    """Stands in for :class:`app.cv.pipeline.VideoPipeline`."""

    detector_name = "fake-detector"
    recognition_mode = "off"

    def __init__(self, config: CameraConfig) -> None:
        self.config = config
        self.camera_id = config.key
        self.started = self.stopped = False
        self.status = SimpleNamespace(
            running=False,
            camera_connected=False,
            model_loaded=True,
            engine="fake",
            fps=0.0,
            capture_fps=0.0,
            inference_ms=0.0,
            latency_ms=0.0,
            frames_processed=0,
            frames_dropped=0,
            recognizer="",
            recognition_ms=0.0,
            people=0,
            last_error=None,
        )

    @property
    def running(self) -> bool:
        return self.status.running

    def start(self) -> None:
        self.started = True
        self.status.running = True

    def stop(self) -> None:
        self.stopped = True
        self.status.running = False

    def connect(self, fps: float = 25.0, people: int = 2) -> None:
        self.status.camera_connected = True
        self.status.fps, self.status.latency_ms, self.status.people = fps, 41.26, people

    def mjpeg_stream(self) -> Iterator[bytes]:
        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\nJPEG\r\n"

    def model_summary(self) -> str:
        return "fake model"

    def camera_summary(self) -> str:
        return f"{self.camera_id} connected"


class Factory:
    """Pipeline factory that remembers what it built."""

    def __init__(self, fail_for: set[str] | None = None) -> None:
        self.built: list[FakePipeline] = []
        self.fail_for = fail_for or set()

    def __call__(self, config: CameraConfig, detector: Any, recognizer: Any) -> FakePipeline:
        assert (detector, recognizer) == ("detector", "recognizer")
        if config.key in self.fail_for:
            raise RuntimeError(f"cannot open {config.key}")
        pipeline = FakePipeline(config)
        self.built.append(pipeline)
        return pipeline


def make_manager(settings: Settings, factory: Factory, *, enabled: bool = True) -> CameraManager:
    return CameraManager(
        settings,
        None,
        enabled=enabled,
        pipeline_factory=factory,
        models_factory=lambda: ("detector", "recognizer"),
    )


def config(camera_id: int = 1, key: str = "gate", **changes: Any) -> CameraConfig:
    values: dict[str, Any] = {
        "id": camera_id,
        "key": key,
        "source": "rtsp://cam/1",
        "enabled": True,
        "mirror": False,
        "hfov_deg": 70.0,
    }
    values.update(changes)
    return CameraConfig(**values)


# --------------------------------------------------------------------------- services
@pytest.mark.parametrize(
    ("source", "kind"),
    [
        ("0", "webcam"),
        ("2", "webcam"),
        ("rtsp://192.168.1.50:554/stream1", "stream"),
        ("HTTPS://cam.example.edu/live.mjpg", "stream"),
        ("videos/gate.mp4", "file"),
        (r"C:\footage\gate.avi", "file"),
    ],
)
def test_source_kind(source: str, kind: str) -> None:
    assert source_kind(source) == kind


@pytest.mark.parametrize(
    ("source", "masked"),
    [
        ("0", "0"),
        ("videos/gate.mp4", "videos/gate.mp4"),
        ("rtsp://cam.local/stream", "rtsp://cam.local/stream"),
        ("rtsp://viewer:s3cret@10.0.0.5:554/s1", "rtsp://viewer:***@10.0.0.5:554/s1"),
        ("http://cam/live?user=a&password=x&fps=10", "http://cam/live?user=a&password=***&fps=10"),
        ("http://cam/live?token=abc", "http://cam/live?token=***"),
    ],
)
def test_mask_source_hides_credentials(source: str, masked: str) -> None:
    assert mask_source(source) == masked


def test_unmask_source_keeps_the_stored_password() -> None:
    current = "rtsp://viewer:s3cret@10.0.0.5:554/s1"
    # The masked value sent back unchanged (or with another path) keeps the password.
    assert unmask_source("rtsp://viewer:***@10.0.0.5:554/s1", current) == current
    assert unmask_source("rtsp://viewer:***@10.0.0.5:554/s2", current).endswith(
        "s3cret@10.0.0.5:554/s2"
    )
    # A new password replaces it; a source without a mask is taken as it is.
    assert unmask_source("rtsp://viewer:new@10.0.0.5:554/s1", current) == (
        "rtsp://viewer:new@10.0.0.5:554/s1"
    )
    assert unmask_source("0", current) == "0"


def test_slugify() -> None:
    assert slugify("Main Gate — North") == "main-gate-north"
    assert slugify("  Café 2  ") == "cafe-2"
    assert slugify("کیمرا") == "camera"  # nothing usable: a generic key
    assert len(slugify("x" * 200)) == 64


def test_bootstrap_registers_the_configured_camera_once(db: Session, settings: Settings) -> None:
    configured = settings.model_copy(
        update={"camera_id": "main_gate", "camera_source": "1", "camera_hfov_deg": 90.0}
    )
    camera = bootstrap_camera(db, configured)
    assert camera is not None
    assert (camera.key, camera.name, camera.source, camera.hfov_deg) == (
        "main-gate",
        "Main Gate",
        "1",
        90.0,
    )
    assert bootstrap_camera(db, configured) is None
    assert len(db.scalars(select(Camera)).all()) == 1


# --------------------------------------------------------------------------- manager
def test_manager_starts_restarts_and_stops_pipelines(settings: Settings) -> None:
    factory = Factory()
    manager = make_manager(settings, factory)

    manager.apply(config())
    first = factory.built[0]
    assert first.started and manager.get(1) is first
    assert manager.live(config()) == {"state": "connecting", "error": None}
    first.connect()
    assert manager.live(config()) == {
        "state": "live",
        "fps": 25.0,
        "latency_ms": 41.3,
        "people": 2,
        "error": None,
    }

    manager.apply(config())  # unchanged: keeps running
    assert len(factory.built) == 1

    manager.apply(config(source="rtsp://cam/2"))  # changed: restarted
    assert first.stopped and len(factory.built) == 2 and manager.get(1) is factory.built[1]

    manager.apply(config(source="rtsp://cam/2", enabled=False))
    assert factory.built[1].stopped and manager.get(1) is None
    assert manager.live(config(enabled=False)) == {"state": "disabled"}

    manager.apply(config(source="rtsp://cam/2"))
    factory.built[2].status.running = False
    factory.built[2].status.last_error = "Cannot open camera"
    assert manager.live(config(source="rtsp://cam/2")) == {
        "state": "stopped",
        "error": "Cannot open camera",
    }


def test_manager_reports_offline_cameras(settings: Settings) -> None:
    factory = Factory()
    manager = make_manager(settings, factory)
    manager.apply(config())
    factory.built[0].status.last_error = "Camera stopped delivering frames"
    assert manager.live(config())["state"] == "offline"


def test_manager_sync_matches_the_registry_and_isolates_failures(settings: Settings) -> None:
    factory = Factory(fail_for={"broken"})
    manager = make_manager(settings, factory)
    manager.sync([config(1, "gate"), config(2, "broken"), config(3, "library")])
    assert [p.camera_id for p in manager.pipelines()] == ["gate", "library"]
    assert manager.primary().camera_id == "gate"
    assert manager.live(config(2, "broken")) == {
        "state": "stopped",
        "error": "Could not start: cannot open broken",
    }

    manager.sync([config(3, "library")])  # gate removed from the registry
    assert factory.built[0].stopped
    assert [p.camera_id for p in manager.pipelines()] == ["library"]
    assert manager.primary().camera_id == "library"

    manager.remove(3)
    assert manager.primary() is None

    manager.sync([config(4, "hall")])
    manager.stop_all()
    assert manager.pipelines() == [] and factory.built[-1].stopped


def test_disabled_manager_never_opens_cameras(settings: Settings) -> None:
    factory = Factory()
    manager = make_manager(settings, factory, enabled=False)
    manager.sync([config()])
    assert factory.built == [] and manager.primary() is None
    assert manager.live(config()) == {"state": "disabled"}


def test_manager_shares_one_set_of_models(settings: Settings) -> None:
    built: list[int] = []

    def models() -> tuple[str, str]:
        built.append(1)
        return "detector", "recognizer"

    manager = CameraManager(
        settings, None, enabled=True, pipeline_factory=Factory(), models_factory=models
    )
    manager.sync([config(1, "a"), config(2, "b"), config(3, "c")])
    assert len(built) == 1


# --------------------------------------------------------------------------- API
@pytest.fixture
def factory(app: FastAPI, anon: TestClient, settings: Settings) -> Iterator[Factory]:
    """Replace the app's camera manager with one that builds fake pipelines."""
    built = Factory()
    app.state.cameras = make_manager(settings, built)
    yield built
    app.state.cameras.stop_all()


GATE = {
    "name": "Main Gate",
    "location": "North entrance",
    "source": "rtsp://viewer:s3cret@10.0.0.5/s1",
}


def _audit(db: Session, action: AuditAction) -> list[AuditEvent]:
    db.expire_all()
    return list(db.scalars(select(AuditEvent).where(AuditEvent.action == action)))


def test_admin_adds_a_camera(client: TestClient, factory: Factory, db: Session) -> None:
    response = client.post("/api/v1/cameras", json=GATE | {"hfov_deg": 95})
    assert response.status_code == 201
    body = response.json()
    assert body["key"] == "main-gate"
    assert body["kind"] == "stream"
    assert body["source"] == "rtsp://viewer:***@10.0.0.5/s1"
    assert (body["enabled"], body["mirror"], body["hfov_deg"]) == (True, False, 95.0)
    assert body["live"]["state"] == "connecting"

    pipeline = factory.built[0]
    assert pipeline.started and pipeline.config.source == GATE["source"]  # the real password
    stored = db.scalar(select(Camera).where(Camera.key == "main-gate"))
    assert stored is not None and stored.source == GATE["source"]

    (event,) = _audit(db, AuditAction.CAMERA_CREATED)
    assert event.details["source"] == "rtsp://viewer:***@10.0.0.5/s1"
    assert "s3cret" not in str(event.details)


def test_camera_keys_are_unique(client: TestClient, factory: Factory) -> None:
    assert client.post("/api/v1/cameras", json=GATE).json()["key"] == "main-gate"
    assert client.post("/api/v1/cameras", json=GATE).json()["key"] == "main-gate-2"
    taken = client.post("/api/v1/cameras", json=GATE | {"key": "main-gate"})
    assert taken.status_code == 409
    assert taken.json()["detail"] == "A camera with this key already exists"
    assert client.post("/api/v1/cameras", json=GATE | {"key": "Main Gate!"}).status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "source": "0"},
        {"name": "Gate", "source": ""},
        {"name": "Gate", "source": "0", "hfov_deg": 5},
        {"name": "Gate", "source": "0", "hfov_deg": 200},
        {"source": "0"},
    ],
)
def test_invalid_cameras_are_rejected(client: TestClient, factory: Factory, payload: dict) -> None:
    assert client.post("/api/v1/cameras", json=payload).status_code == 422


def test_editing_keeps_the_password_and_restarts_only_on_change(
    client: TestClient, factory: Factory, db: Session
) -> None:
    camera = client.post("/api/v1/cameras", json=GATE).json()
    url = f"/api/v1/cameras/{camera['id']}"

    # Renaming does not touch the video, so the pipeline keeps running.
    renamed = client.patch(url, json={"name": "Gate A", "location": None})
    assert renamed.status_code == 200
    assert (renamed.json()["name"], renamed.json()["location"]) == ("Gate A", None)
    assert len(factory.built) == 1

    # The masked source sent back with a new path keeps the stored password.
    moved = client.patch(url, json={"source": "rtsp://viewer:***@10.0.0.5/s2", "mirror": True})
    assert moved.json()["source"] == "rtsp://viewer:***@10.0.0.5/s2"
    assert len(factory.built) == 2 and factory.built[0].stopped
    assert factory.built[1].config.source == "rtsp://viewer:s3cret@10.0.0.5/s2"
    assert factory.built[1].config.mirror is True

    # null for a required field means "leave it".
    assert client.patch(url, json={"enabled": None, "name": None}).json()["name"] == "Gate A"

    events = _audit(db, AuditAction.CAMERA_UPDATED)
    assert len(events) == 2
    assert events[0].details["changes"]["name"] == ["Main Gate", "Gate A"]
    assert events[1].details["changes"]["source"] == [
        "rtsp://viewer:***@10.0.0.5/s1",
        "rtsp://viewer:***@10.0.0.5/s2",
    ]
    assert "s3cret" not in str([e.details for e in events])


def test_disabling_a_camera_stops_it(client: TestClient, factory: Factory) -> None:
    camera = client.post("/api/v1/cameras", json=GATE).json()
    body = client.patch(f"/api/v1/cameras/{camera['id']}", json={"enabled": False}).json()
    assert body["live"]["state"] == "disabled"
    assert factory.built[0].stopped
    status = client.get(f"/api/v1/cameras/{camera['id']}/status").json()
    assert (status["enabled"], status["running"], status["camera_id"]) == (
        False,
        False,
        "main-gate",
    )


def test_removing_a_camera(client: TestClient, factory: Factory, db: Session) -> None:
    camera = client.post("/api/v1/cameras", json=GATE).json()
    assert client.delete(f"/api/v1/cameras/{camera['id']}").status_code == 204
    assert factory.built[0].stopped
    assert client.get(f"/api/v1/cameras/{camera['id']}").status_code == 404
    assert client.get("/api/v1/cameras").json() == []
    (event,) = _audit(db, AuditAction.CAMERA_DELETED)
    assert event.details == {"camera": "main-gate", "name": "Main Gate"}


def test_live_stream_and_status_of_one_camera(client: TestClient, factory: Factory) -> None:
    camera = client.post("/api/v1/cameras", json=GATE).json()
    factory.built[0].connect(fps=29.97, people=3)

    with client.stream("GET", f"/api/v1/cameras/{camera['id']}/stream") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("multipart/x-mixed-replace")
        assert response.headers["cache-control"] == "no-cache, no-store"
        assert b"JPEG" in next(response.iter_bytes())

    status = client.get(f"/api/v1/cameras/{camera['id']}/status").json()
    assert (status["running"], status["camera_connected"], status["fps"], status["people"]) == (
        True,
        True,
        30.0,
        3,
    )
    listed = client.get("/api/v1/cameras").json()
    assert listed[0]["live"]["state"] == "live" and listed[0]["live"]["people"] == 3

    factory.built[0].stop()
    stopped = client.get(f"/api/v1/cameras/{camera['id']}/stream")
    assert stopped.status_code == 503
    assert stopped.json()["detail"] == "Camera is not running"
    assert client.get("/api/v1/cameras/999/stream").status_code == 404


def test_default_stream_follows_the_first_running_camera(
    client: TestClient, factory: Factory
) -> None:
    assert client.get("/api/v1/video_feed").status_code == 503
    assert client.get("/api/v1/video_feed/status").json()["running"] is False
    client.post("/api/v1/cameras", json=GATE)
    client.post("/api/v1/cameras", json={"name": "Library", "source": "1"})
    status = client.get("/api/v1/video_feed/status").json()
    assert (status["running"], status["camera_id"]) == (True, "main-gate")
    with client.stream("GET", "/api/v1/video_feed") as response:
        assert response.status_code == 200


def test_camera_roles(client_as: Callable[[Role], TestClient], factory: Factory) -> None:
    admin, security, student = (
        client_as(Role.ADMIN),
        client_as(Role.SECURITY),
        client_as(Role.STUDENT),
    )
    camera = admin.post("/api/v1/cameras", json=GATE).json()
    url = f"/api/v1/cameras/{camera['id']}"

    assert security.get("/api/v1/cameras").status_code == 200
    assert security.get(f"{url}/status").status_code == 200
    assert security.post("/api/v1/cameras", json=GATE).status_code == 403
    assert security.patch(url, json={"name": "x"}).status_code == 403
    assert security.delete(url).status_code == 403
    for path in ("/api/v1/cameras", url, f"{url}/status", f"{url}/stream"):
        assert student.get(path).status_code == 403
    assert client_as(Role.OWNER).delete(url).status_code == 204


def test_cameras_need_sign_in(anon: TestClient) -> None:
    assert anon.get("/api/v1/cameras").status_code == 401


def test_camera_errors_are_translated(client: TestClient, factory: Factory) -> None:
    response = client.get("/api/v1/cameras/999", headers={"Accept-Language": "ur"})
    assert response.status_code == 404
    assert response.json()["detail"] == "کیمرا نہیں ملا۔"


# --------------------------------------------------------------------------- start-up
def test_startup_registers_and_opens_the_configured_camera(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    factory = Factory()
    monkeypatch.setattr(CameraManager, "_build_pipeline", lambda self, c, d, r: factory(c, d, r))
    monkeypatch.setattr(CameraManager, "_build_models", lambda self: ("detector", "recognizer"))
    app = create_app(settings.model_copy(update={"camera_enabled": True, "camera_id": "webcam"}))
    with TestClient(app):
        assert [p.camera_id for p in app.state.cameras.pipelines()] == ["webcam"]
        with app.state.session_factory() as db:
            (camera,) = db.scalars(select(Camera)).all()
        assert (camera.key, camera.source) == ("webcam", settings.camera_source)
    assert factory.built[0].stopped  # stopped on shutdown

    # Next start: the registry already has a camera, so nothing new is registered.
    app = create_app(settings.model_copy(update={"camera_enabled": True, "camera_id": "other"}))
    with TestClient(app):
        assert [p.camera_id for p in app.state.cameras.pipelines()] == ["webcam"]


def test_startup_with_cameras_switched_off(app: FastAPI, anon: TestClient, db: Session) -> None:
    assert app.state.cameras is not None and app.state.cameras.pipelines() == []
    assert db.scalars(select(Camera)).all() == []


def test_readiness_summarises_every_camera(
    client: TestClient, factory: Factory, app: FastAPI
) -> None:
    for name in ("Gate", "Library", "Hall"):
        client.post("/api/v1/cameras", json={"name": name, "source": "0"})
    factory.built[0].connect()
    factory.built[1].connect()
    camera = client.get("/health/ready").json()["components"]["camera"]
    assert camera == {"status": "degraded", "detail": "2 of 3 cameras live (offline: hall)"}
    factory.built[2].connect()
    camera = client.get("/health/ready").json()["components"]["camera"]
    assert camera == {"status": "ok", "detail": "3 of 3 cameras live"}


def test_bootstrap_skips_an_empty_source(db: Session, settings: Settings) -> None:
    assert bootstrap_camera(db, settings.model_copy(update={"camera_source": " "})) is None
    assert db.scalars(select(Camera)).all() == []
