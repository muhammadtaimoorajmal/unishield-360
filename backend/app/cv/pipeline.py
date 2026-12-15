"""Background video pipeline: capture → detect → track → policy rules → events.

Lifecycle: the camera is opened in the worker thread when :meth:`VideoPipeline.start`
is called (never at import time), and is reopened automatically after failures.
Each processed frame is JPEG-encoded once and shared with every MJPEG viewer.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.cv.detector import Detection, PersonDetector
from app.cv.proximity import GenderProximityAnalyzer
from app.cv.taxonomy import Gender
from app.cv.tracker import CentroidTracker
from app.models import Violation
from app.models.enums import ViolationType

logger = logging.getLogger(__name__)

# Detector boxes are extended upwards by this share of their height before tracking
# and drawing, as the prototype did, so the overlay frames the whole person.
DEFAULT_HEAD_EXPANSION = 0.45
MAX_CONSECUTIVE_READ_FAILURES = 30
MJPEG_BOUNDARY = "frame"

GREEN, RED, WHITE = (60, 170, 40), (40, 40, 220), (255, 255, 255)


@dataclass(slots=True)
class PolicyEvent:
    type: ViolationType
    details: str
    frame: np.ndarray
    confidence: float


@dataclass(slots=True)
class PipelineStatus:
    running: bool = False
    camera_connected: bool = False
    model_loaded: bool = False
    frames_processed: int = 0
    last_frame_at: float | None = None
    last_error: str | None = None
    fps: float = 0.0
    inference_ms: float = 0.0


def expand_upwards(detection: Detection, ratio: float) -> Detection:
    """Extend a box upwards by ``ratio`` of its height (clipped at the frame top)."""
    x1, y1, x2, y2, conf, class_id = detection
    return (x1, max(0, y1 - int((y2 - y1) * ratio)), x2, y2, conf, class_id)


def draw_label(
    frame: np.ndarray, text: str, box: tuple[int, int, int, int], color: tuple[int, int, int]
) -> None:
    """Draw a box with a filled caption above it (inside the frame when at the top)."""
    x1, y1, x2, y2 = box
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
    (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    top = y1 - th - baseline - 6
    if top < 0:
        top = y1
    cv2.rectangle(frame, (x1, top), (x1 + tw + 8, top + th + baseline + 6), color, -1)
    cv2.putText(
        frame,
        text,
        (x1 + 4, top + th + 3),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        WHITE,
        1,
        cv2.LINE_AA,
    )


def snapshot_filename(event_type: str, now: datetime | None = None) -> str:
    """Collision-free snapshot name (the prototype dropped the day: audit A-05)."""
    now = now or datetime.now(UTC)
    return f"{event_type}_{now:%Y%m%d_%H%M%S_%f}_{uuid.uuid4().hex[:6]}.jpg"


class VideoPipeline:
    def __init__(
        self,
        *,
        camera_id: str,
        source: int | str,
        detector: PersonDetector,
        session_factory: Callable[[], Session],
        snapshot_dir: Path,
        snapshot_prefix: str = "violations",
        frame_size: tuple[int, int] = (640, 480),
        mirror: bool = True,
        proximity_threshold_px: float = 150.0,
        cooldown_seconds: float = 60.0,
        reconnect_seconds: float = 5.0,
        head_expansion: float = DEFAULT_HEAD_EXPANSION,
    ) -> None:
        self.camera_id = camera_id
        self.source = source
        self.detector = detector
        self.session_factory = session_factory
        self.snapshot_dir = Path(snapshot_dir)
        # Stored paths are relative to the media directory, e.g. "violations/x.jpg".
        self.snapshot_prefix = snapshot_prefix.strip("/")
        self.frame_size = frame_size
        self.mirror = mirror
        self.cooldown_seconds = cooldown_seconds
        self.reconnect_seconds = reconnect_seconds
        self.head_expansion = head_expansion

        self.tracker = CentroidTracker(max_disappeared=15, max_distance=150)
        self.proximity = GenderProximityAnalyzer(proximity_threshold_pixels=proximity_threshold_px)

        self._cooldowns: dict[str, float] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: cv2.VideoCapture | None = None

        self._frame_cond = threading.Condition()
        self._jpeg: bytes | None = None
        self._frame_seq = 0
        self._status = PipelineStatus(model_loaded=detector.loaded)

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._status.running = True
        self._thread = threading.Thread(
            target=self._run, name=f"video-{self.camera_id}", daemon=True
        )
        self._thread.start()
        logger.info("Video pipeline started (camera=%s, source=%s)", self.camera_id, self.source)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        with self._frame_cond:
            self._frame_cond.notify_all()
        if self._thread:
            self._thread.join(timeout=timeout)
        self._release_capture()
        self._status.running = False
        self._status.camera_connected = False
        logger.info("Video pipeline stopped (camera=%s)", self.camera_id)

    @property
    def running(self) -> bool:
        return self._status.running and not self._stop.is_set()

    @property
    def status(self) -> PipelineStatus:
        return self._status

    def model_summary(self) -> str:
        """One-line model description for health checks, e.g. ``3 policy classes · 21 ms``."""
        taxonomy = self.detector.taxonomy
        summary = f"{len(taxonomy.policy_class_ids)} policy classes"
        if self._status.inference_ms:
            summary += f" · {self._status.inference_ms:.0f} ms/frame"
        return summary

    # ------------------------------------------------------------------ streaming
    def mjpeg_stream(self, wait_timeout: float = 1.0) -> Iterator[bytes]:
        """Yield each new frame once, as multipart MJPEG chunks, until stopped."""
        last_seq = -1
        while self.running:
            seen = last_seq
            with self._frame_cond:
                self._frame_cond.wait_for(
                    lambda seen=seen: self._frame_seq != seen or not self.running,
                    timeout=wait_timeout,
                )
                if self._frame_seq == last_seq or self._jpeg is None:
                    continue
                last_seq, jpeg = self._frame_seq, self._jpeg
            yield (
                f"--{MJPEG_BOUNDARY}\r\nContent-Type: image/jpeg\r\n\r\n".encode() + jpeg + b"\r\n"
            )

    # ------------------------------------------------------------------ worker
    def _open_capture(self) -> bool:
        capture = cv2.VideoCapture(self.source)
        if not capture.isOpened():
            capture.release()
            self._status.camera_connected = False
            self._status.last_error = f"Cannot open camera source {self.source!r}"
            return False
        self._capture = capture
        self._status.camera_connected = True
        self._status.last_error = None
        logger.info("Camera %s connected", self.camera_id)
        return True

    def _release_capture(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def _run(self) -> None:
        failures = 0
        while not self._stop.is_set():
            if self._capture is None and not self._open_capture():
                logger.warning(
                    "%s; retrying in %.0f s", self._status.last_error, self.reconnect_seconds
                )
                self._stop.wait(self.reconnect_seconds)
                continue

            assert self._capture is not None
            ok, frame = self._capture.read()
            if not ok:
                failures += 1
                if failures >= MAX_CONSECUTIVE_READ_FAILURES:
                    logger.warning(
                        "Camera %s stopped delivering frames; reconnecting", self.camera_id
                    )
                    self._release_capture()
                    self._status.camera_connected = False
                    failures = 0
                else:
                    self._stop.wait(0.05)
                continue
            failures = 0

            try:
                annotated, events = self.process_frame(frame)
                for event in events:
                    self._record(event)
                self._publish(annotated)
            except Exception:  # keep the worker alive; one bad frame must not stop monitoring
                logger.exception("Error while processing a frame")
                self._status.last_error = "frame processing error (see logs)"

        self._release_capture()

    def _publish(self, frame: np.ndarray) -> None:
        ok, buffer = cv2.imencode(".jpg", frame)
        if not ok:
            return
        now = time.monotonic()
        status = self._status
        if status.last_frame_at is not None:
            instant = 1.0 / max(now - status.last_frame_at, 1e-6)
            status.fps = instant if status.fps == 0 else 0.9 * status.fps + 0.1 * instant
        status.last_frame_at = now
        status.frames_processed += 1
        with self._frame_cond:
            self._jpeg = buffer.tobytes()
            self._frame_seq += 1
            self._frame_cond.notify_all()

    # ------------------------------------------------------------------ analysis
    def _cooldown_ok(self, key: str) -> bool:
        now = time.monotonic()
        last = self._cooldowns.get(key)
        if last is not None and now - last < self.cooldown_seconds:
            return False
        self._cooldowns[key] = now
        return True

    def process_frame(self, frame: np.ndarray) -> tuple[np.ndarray, list[PolicyEvent]]:
        """Analyse one frame. Returns the annotated frame and the events to record."""
        if self.mirror:
            frame = cv2.flip(frame, 1)
        frame = cv2.resize(frame, self.frame_size)
        h, w = frame.shape[:2]

        events: list[PolicyEvent] = []
        people: list[dict[str, Any]] = []
        taxonomy = self.detector.taxonomy

        detections = [expand_upwards(d, self.head_expansion) for d in self.detector.detect(frame)]
        timings = getattr(self.detector, "timings", None)
        if timings is not None:
            self._status.inference_ms = timings.total_ms

        for obj in self.tracker.update(detections):
            x1, y1, x2, y2 = obj["box"]
            x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1:
                continue

            meaning = taxonomy.meaning(obj["class_id"])
            if meaning.role is None:  # never produced by the detector; defensive
                continue
            obj.update(gender=meaning.gender)
            people.append(obj)

            if meaning.uniform_violation and self._cooldown_ok(f"uniform_{obj['track_id']}"):
                events.append(
                    PolicyEvent(
                        ViolationType.UNIFORM,
                        f"Track {obj['track_id']}: male student not in uniform",
                        frame,
                        confidence=float(obj["conf"]),
                    )
                )

            color = RED if meaning.uniform_violation else GREEN
            label = f"#{obj['track_id']} {meaning.overlay_label} {obj['conf']:.0%}"
            draw_label(frame, label, (x1, y1, x2, y2), color)

        by_id = {p["track_id"]: p for p in people}
        for flag in self.proximity.analyze(people):
            id1, id2 = flag["track_ids"]
            p1, p2 = by_id[id1], by_id[id2]
            c1 = ((p1["box"][0] + p1["box"][2]) // 2, (p1["box"][1] + p1["box"][3]) // 2)
            c2 = ((p2["box"][0] + p2["box"][2]) // 2, (p2["box"][1] + p2["box"][3]) // 2)
            cv2.line(frame, c1, c2, RED, 2)
            cv2.putText(
                frame,
                "PROXIMITY WARNING",
                (min(c1[0], c2[0]), max(15, min(c1[1], c2[1]) - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                RED,
                2,
            )
            key = "proximity_{}_{}".format(*sorted((id1, id2)))
            if self._cooldown_ok(key):
                male, female = (p1, p2) if p1["gender"] is Gender.MALE else (p2, p1)
                events.append(
                    PolicyEvent(
                        ViolationType.PROXIMITY,
                        f"Male (track {male['track_id']}) and female "
                        f"(track {female['track_id']}) close together",
                        frame,
                        confidence=float(min(p1["conf"], p2["conf"])),
                    )
                )

        # Snapshots are taken after all overlays are drawn.
        for event in events:
            event.frame = frame.copy()
        return frame, events

    def _record(self, event: PolicyEvent) -> None:
        filename = snapshot_filename(event.type.value)
        try:
            self.snapshot_dir.mkdir(parents=True, exist_ok=True)
            if not cv2.imwrite(str(self.snapshot_dir / filename), event.frame):
                raise OSError(f"could not write snapshot {filename}")
            with self.session_factory() as db:
                db.add(
                    Violation(
                        type=event.type.value,
                        camera_id=self.camera_id,
                        snapshot_path=f"{self.snapshot_prefix}/{filename}",
                        confidence_score=round(event.confidence, 4),
                        details=event.details,
                    )
                )
                db.commit()
            logger.info("Recorded %s event: %s", event.type.value, event.details)
        except Exception:
            logger.exception("Failed to record %s event", event.type.value)
