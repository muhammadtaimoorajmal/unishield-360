"""One video pipeline per camera, started, restarted and stopped as cameras change.

Every pipeline runs its own capture, processing and evidence threads, so a camera
that drops out never stalls the others, and each reconnects on its own. The heavy
models are loaded once and shared: the person detector and the recogniser are used
through locks, because an inference engine runs one request at a time.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CameraConfig:
    """The settings of one camera that its pipeline is built from."""

    id: int
    key: str
    source: str
    enabled: bool = True
    mirror: bool = False
    hfov_deg: float = 70.0

    @classmethod
    def of(cls, camera: Any) -> CameraConfig:
        return cls(
            id=camera.id,
            key=camera.key,
            source=camera.source,
            enabled=camera.enabled,
            mirror=camera.mirror,
            hfov_deg=camera.hfov_deg,
        )

    @property
    def source_value(self) -> int | str:
        text = self.source.strip()
        return int(text) if text.isdigit() else text


class SharedDetector:
    """A detector used by several pipelines: one detection at a time, timings per caller."""

    def __init__(self, detector: Any) -> None:
        self._detector = detector
        self._lock = threading.Lock()
        self._local = threading.local()

    def detect(self, frame: Any) -> Any:
        with self._lock:
            detections = self._detector.detect(frame)
            self._local.timings = getattr(self._detector, "timings", None)
        return detections

    @property
    def timings(self) -> Any:
        return getattr(self._local, "timings", None) or getattr(self._detector, "timings", None)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._detector, name)


class SharedRecognizer:
    """A recogniser used by several pipelines' recognition workers, one look at a time."""

    def __init__(self, recognizer: Any) -> None:
        self._recognizer = recognizer
        self._lock = threading.Lock()

    def observe(self, crops: Any) -> Any:
        with self._lock:
            return self._recognizer.observe(crops)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._recognizer, name)


PipelineFactory = Callable[[CameraConfig, Any, Any], Any]


class CameraManager:
    """Keeps exactly one running pipeline per enabled camera.

    ``enabled`` is the server-wide switch (``UNISHIELD_CAMERA_ENABLED``): when it is
    off, cameras can still be registered and edited, but none is opened.
    """

    def __init__(
        self,
        settings: Settings,
        session_factory: Callable[[], Any] | None,
        *,
        enabled: bool,
        pipeline_factory: PipelineFactory | None = None,
        models_factory: Callable[[], tuple[Any, Any]] | None = None,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.enabled = enabled
        self._pipeline_factory = pipeline_factory or self._build_pipeline
        self._models_factory = models_factory or self._build_models
        self._models: tuple[Any, Any] | None = None
        self._pipelines: dict[int, Any] = {}
        self._configs: dict[int, CameraConfig] = {}
        #: Why a camera could not be started (e.g. a model failed to load), for the API.
        self._errors: dict[int, str] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ models
    def _build_models(self) -> tuple[Any, Any]:
        from app.cv.factory import build_detector, build_recognizer_or_none, missing_model_files

        for path in missing_model_files(self.settings):
            logger.error("Model file missing: %s (run: python scripts/download_models.py)", path)
        recognizer = build_recognizer_or_none(self.settings)
        return (
            SharedDetector(build_detector(self.settings)),
            SharedRecognizer(recognizer) if recognizer is not None else None,
        )

    def _shared_models(self) -> tuple[Any, Any]:
        if self._models is None:
            self._models = self._models_factory()
        return self._models

    def _build_pipeline(self, config: CameraConfig, detector: Any, recognizer: Any) -> Any:
        from app.cv.factory import build_pipeline

        settings = self.settings.model_copy(
            update={"camera_id": config.key, "camera_hfov_deg": config.hfov_deg}
        )
        return build_pipeline(
            settings,
            self.session_factory,
            detector=detector,
            recognizer=recognizer,
            source=config.source_value,
            mirror=config.mirror,
        )

    # ------------------------------------------------------------------ control
    def apply(self, config: CameraConfig) -> None:
        """Start, restart or stop the camera's pipeline to match ``config``."""
        with self._lock:
            running = self._configs.get(config.id)
            if config.enabled and self.enabled:
                if running == config and config.id in self._pipelines:
                    return
                self._stop(config.id)
                self._configs[config.id] = config
                try:
                    detector, recognizer = self._shared_models()
                    pipeline = self._pipeline_factory(config, detector, recognizer)
                    pipeline.start()
                except Exception as exc:
                    self._errors[config.id] = f"Could not start: {exc}".strip()
                    raise
                self._errors.pop(config.id, None)
                self._pipelines[config.id] = pipeline
                logger.info("Camera %s started (%s)", config.key, config.id)
            else:
                self._stop(config.id)
                self._errors.pop(config.id, None)
                self._configs[config.id] = config

    def remove(self, camera_id: int) -> None:
        with self._lock:
            self._stop(camera_id)
            self._configs.pop(camera_id, None)
            self._errors.pop(camera_id, None)

    def sync(self, configs: Iterable[CameraConfig]) -> None:
        """Match the running pipelines to the full list of cameras."""
        configs = list(configs)
        with self._lock:
            for camera_id in set(self._configs) - {c.id for c in configs}:
                self.remove(camera_id)
            for config in configs:
                try:
                    self.apply(config)
                except Exception:  # one broken camera must not keep the others off
                    logger.exception("Camera %s could not be started", config.key)

    def stop_all(self) -> None:
        with self._lock:
            for camera_id in list(self._pipelines):
                self._stop(camera_id)

    def _stop(self, camera_id: int) -> None:
        pipeline = self._pipelines.pop(camera_id, None)
        if pipeline is not None:
            pipeline.stop()
            logger.info("Camera %s stopped", self._configs.get(camera_id, camera_id))

    # ------------------------------------------------------------------ queries
    def get(self, camera_id: int) -> Any | None:
        return self._pipelines.get(camera_id)

    def primary(self) -> Any | None:
        """The running pipeline of the camera with the lowest id (the default view)."""
        with self._lock:
            for camera_id in sorted(self._pipelines):
                return self._pipelines[camera_id]
        return None

    def pipelines(self) -> list[Any]:
        with self._lock:
            return [self._pipelines[i] for i in sorted(self._pipelines)]

    def live(self, config: CameraConfig) -> dict[str, Any]:
        """The camera's live state, for the API."""
        if not self.enabled or not config.enabled:
            return {"state": "disabled"}
        pipeline = self._pipelines.get(config.id)
        if pipeline is None:
            return {"state": "stopped", "error": self._errors.get(config.id)}
        status = pipeline.status
        if not status.running:
            return {"state": "stopped", "error": status.last_error}
        if status.camera_connected:
            return {
                "state": "live",
                "fps": round(status.fps, 1),
                "latency_ms": round(status.latency_ms, 1),
                "people": status.people,
                "error": None,
            }
        state = "offline" if status.last_error else "connecting"
        return {"state": state, "error": status.last_error}
