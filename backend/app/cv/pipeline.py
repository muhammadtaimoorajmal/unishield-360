"""Background video pipeline: capture → detect → track → recognise → policy rules → events.

Two threads keep live video smooth and current:

* the **capture** thread reads the camera as fast as it delivers frames and keeps
  only the newest one, so a slow step never builds up a backlog of old frames;
* the **processing** thread always takes the newest frame, runs detection, tracking
  and the policy rules, and publishes the annotated frame;
* the **recognition** thread (:class:`~app.cv.recognition.RecognitionWorker`) looks
  at a few people per frame and decides, over several looks, whether each is a man or
  a woman and whether a man wears the uniform. The video never waits for it.

When processing is slower than the camera, frames are dropped (and counted) instead
of queued, so the picture on screen is never more than one frame behind. Events are
written to disk and the database on a third, background thread.

Lifecycle: the camera is opened when :meth:`VideoPipeline.start` is called (never at
import time) and is reopened automatically after failures. A video file used as a
source plays at its own frame rate and loops, which is useful for demonstrations.
Each processed frame is JPEG-encoded once and shared with every MJPEG viewer.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.cv.detector import Detection
from app.cv.evidence import EvidenceBook
from app.cv.proximity import CameraModel, GenderMixingAnalyzer
from app.cv.recognition import (
    AttributeRecognizer,
    Observation,
    RecognitionJob,
    RecognitionWorker,
    person_crops,
)
from app.cv.sources import mask_source
from app.cv.taxonomy import ClassMeaning, Gender
from app.cv.tracker import ByteTracker
from app.models import Violation
from app.models.enums import ViolationType

logger = logging.getLogger(__name__)

# Boxes of the custom policy-class model are extended upwards by this share of their
# height before tracking and drawing, as the prototype did, so the overlay frames the
# whole person. The general person detector already frames the whole person.
DEFAULT_HEAD_EXPANSION = 0.45
MAX_CONSECUTIVE_READ_FAILURES = 30
#: Seconds without a new frame after which the live figures (fps, people) read zero.
STALE_SECONDS = 3.0
MJPEG_BOUNDARY = "frame"
DEFAULT_JPEG_QUALITY = 80
VIDEO_FILE_SUFFIXES = frozenset(
    {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".webm", ".wmv"}
)
# Weight of the newest sample in the moving averages of rates and latencies.
SMOOTHING = 0.1

# Overlay colours (BGR). The monitoring page legend uses the same colours.
GREEN, RED, WHITE = (60, 170, 40), (40, 40, 220), (255, 255, 255)
VIOLET, BLUE, GREY = (170, 60, 150), (200, 120, 30), (130, 130, 130)
#: Margin given to one detection of the custom model's policy classes.
CLASS_EVIDENCE = 0.05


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
    #: Inference engine and device, e.g. ``onnxruntime · CPU``.
    engine: str = ""
    frames_captured: int = 0
    frames_processed: int = 0
    #: Camera frames replaced by a newer one before they could be processed.
    frames_dropped: int = 0
    last_frame_at: float | None = None
    last_error: str | None = None
    #: Annotated frames published per second (what viewers see).
    fps: float = 0.0
    #: Frames delivered by the camera per second.
    capture_fps: float = 0.0
    #: Detector time per frame: pre-processing, network and decoding.
    inference_ms: float = 0.0
    #: Time from a frame leaving the camera to its annotated version being published.
    latency_ms: float = 0.0
    #: Person recogniser and its device, e.g. ``SigLIP · openvino · GPU``.
    recognizer: str = ""
    #: Recogniser time per crop.
    recognition_ms: float = 0.0
    #: People tracked in the latest frame.
    people: int = 0


def _smooth(current: float, sample: float) -> float:
    return sample if current == 0 else (1 - SMOOTHING) * current + SMOOTHING * sample


def is_video_file(source: int | str) -> bool:
    """Whether the source is a local video file (paced and looped) rather than a camera."""
    return (
        isinstance(source, str)
        and "://" not in source
        and Path(source).suffix.lower() in VIDEO_FILE_SUFFIXES
    )


def fit_frame(frame: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Resize to fit inside ``size`` (width, height), keeping the aspect ratio.

    Portrait and 4K sources are scaled, never squashed: a squashed person looks
    wider and shorter, which misleads both the detector and the distance estimate.
    """
    height, width = frame.shape[:2]
    if (width, height) == size:
        return frame
    ratio = min(size[0] / width, size[1] / height)
    target = (max(1, round(width * ratio)), max(1, round(height * ratio)))
    interpolation = cv2.INTER_AREA if ratio < 1 else cv2.INTER_LINEAR
    return cv2.resize(frame, target, interpolation=interpolation)


def observation_for(meaning: ClassMeaning) -> Observation | None:
    """Evidence from one detection of the custom model's policy classes."""
    if meaning.gender is None:
        return None
    male = CLASS_EVIDENCE if meaning.gender is Gender.MALE else -CLASS_EVIDENCE
    if meaning.gender is Gender.FEMALE:
        return Observation(male)
    uniform = -CLASS_EVIDENCE if meaning.uniform_violation else CLASS_EVIDENCE
    return Observation(male, uniform, views=3)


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


def draw_tag(frame: np.ndarray, text: str, a: tuple[int, int], b: tuple[int, int]) -> None:
    """A filled red caption centred on the line between two people."""
    (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    cx, cy = (a[0] + b[0]) // 2, (a[1] + b[1]) // 2
    x1 = min(max(0, cx - tw // 2 - 4), max(0, frame.shape[1] - tw - 8))
    y1 = min(max(0, cy - th - baseline - 8), max(0, frame.shape[0] - th - baseline - 6))
    cv2.rectangle(frame, (x1, y1), (x1 + tw + 8, y1 + th + baseline + 6), RED, -1)
    cv2.putText(
        frame, text, (x1 + 4, y1 + th + 3), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE, 1, cv2.LINE_AA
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
        detector: Any,
        session_factory: Callable[[], Session] | None,
        snapshot_dir: Path,
        snapshot_prefix: str = "violations",
        frame_size: tuple[int, int] = (640, 480),
        mirror: bool = True,
        recognizer: AttributeRecognizer | None = None,
        uniform_enabled: bool = True,
        mixing_enabled: bool = True,
        mixing_distance_m: float = 5.0,
        mixing_min_seconds: float = 1.0,
        camera_hfov_deg: float = 70.0,
        person_height_m: float = 1.7,
        track_threshold: float = 0.5,
        recognitions_per_frame: int = 2,
        cooldown_seconds: float = 60.0,
        reconnect_seconds: float = 5.0,
        head_expansion: float = DEFAULT_HEAD_EXPANSION,
        jpeg_quality: int = DEFAULT_JPEG_QUALITY,
    ) -> None:
        """Create a pipeline; nothing is opened until :meth:`start`.

        ``detector`` is either the general person detector (people only; gender and
        uniform come from ``recognizer``) or the custom policy-class model, whose
        classes are evidence in themselves (it has a ``taxonomy``).
        """
        self.camera_id = camera_id
        self.source = source
        #: The source for log lines and error messages, with any password masked.
        self.display_source = mask_source(str(source))
        self.detector = detector
        self.session_factory = session_factory
        self.snapshot_dir = Path(snapshot_dir)
        # Stored paths are relative to the media directory, e.g. "violations/x.jpg".
        self.snapshot_prefix = snapshot_prefix.strip("/")
        self.frame_size = frame_size
        self.mirror = mirror
        self.recognizer = recognizer
        self.uniform_enabled = uniform_enabled
        self.mixing_enabled = mixing_enabled
        self.camera_hfov_deg = camera_hfov_deg
        self.person_height_m = person_height_m
        self.recognitions_per_frame = max(1, recognitions_per_frame)
        self.cooldown_seconds = cooldown_seconds
        self.reconnect_seconds = reconnect_seconds
        self.taxonomy = getattr(detector, "taxonomy", None)
        self.head_expansion = head_expansion if self.taxonomy is not None else 0.0
        self.jpeg_quality = jpeg_quality
        self.is_file = is_video_file(source)
        if recognizer is not None:
            self.uniform_description = recognizer.policy.description
        else:
            self.uniform_description = "white shirt with black or grey trousers"

        # The custom model reports only boxes above its own threshold, so any of them
        # may start a track; the general detector also reports weak boxes for ByteTrack.
        custom = self.taxonomy is not None
        self.tracker = ByteTracker(
            track_threshold=track_threshold,
            new_track_threshold=track_threshold if custom else track_threshold + 0.1,
        )
        self.evidence = EvidenceBook(
            uniform_threshold=recognizer.policy.threshold if recognizer is not None else 0.01
        )
        self.mixing = GenderMixingAnalyzer(
            distance_m=mixing_distance_m, min_seconds=mixing_min_seconds
        )
        self.worker = RecognitionWorker(recognizer) if recognizer is not None else None

        self._cooldowns: dict[str, float] = {}
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._capture: cv2.VideoCapture | None = None
        self._recorder: ThreadPoolExecutor | None = None

        # Newest camera frame: (sequence number, frame, monotonic capture time).
        self._latest_cond = threading.Condition()
        self._latest: tuple[int, np.ndarray, float] | None = None
        self._frame_interval = 0.0  # smoothed seconds between published frames
        self._taken_seq = 0

        # Newest annotated JPEG, shared with every viewer.
        self._frame_cond = threading.Condition()
        self._jpeg: bytes | None = None
        self._frame_seq = 0
        self._status = PipelineStatus(
            model_loaded=detector.loaded,
            engine=getattr(detector, "engine_label", ""),
            recognizer=recognizer.label if recognizer is not None else "",
        )

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if any(thread.is_alive() for thread in self._threads):
            return
        self._stop.clear()
        self._status.running = True
        self._recorder = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix=f"events-{self.camera_id}"
        )
        self._threads = [
            threading.Thread(target=target, name=f"{role}-{self.camera_id}", daemon=True)
            for role, target in (("capture", self._capture_loop), ("video", self._process_loop))
        ]
        for thread in self._threads:
            thread.start()
        if self.worker is not None:
            self.worker.start()
        logger.info(
            "Video pipeline started (camera=%s, source=%s, engine=%s)",
            self.camera_id,
            self.display_source,
            self._status.engine or "none",
        )

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        for condition in (self._latest_cond, self._frame_cond):
            with condition:
                condition.notify_all()
        for thread in self._threads:
            thread.join(timeout=timeout)
        self._threads = []
        if self.worker is not None:
            self.worker.stop(timeout)
        self._release_capture()
        if self._recorder is not None:
            self._recorder.shutdown(wait=True)  # finish writing events already raised
            self._recorder = None
        self._status.running = False
        self._status.camera_connected = False
        logger.info("Video pipeline stopped (camera=%s)", self.camera_id)

    @property
    def running(self) -> bool:
        return self._status.running and not self._stop.is_set()

    @property
    def status(self) -> PipelineStatus:
        return self._status

    @property
    def recognition_mode(self) -> str:
        """``recogniser``, ``detector`` (the custom model's classes) or ``off``."""
        if self.taxonomy is not None:
            return "detector"
        return "recogniser" if self.recognizer is not None else "off"

    @property
    def detector_name(self) -> str:
        if self.taxonomy is not None:
            return f"{len(self.taxonomy.policy_class_ids)} policy classes"
        return getattr(self.detector, "title", "Person detector")

    def model_summary(self) -> str:
        """One-line model description for health checks.

        For example ``YOLOX-tiny · openvino · GPU (Intel Iris Xe Graphics) · 14 ms/frame``,
        or ``3 policy classes · ...`` for the custom model.
        """
        parts = [self.detector_name]
        if self._status.engine:
            parts.append(self._status.engine)
        if self._status.inference_ms:
            parts.append(f"{self._status.inference_ms:.0f} ms/frame")
        return " · ".join(parts)

    def camera_summary(self) -> str:
        """One-line camera description for health checks, e.g. ``30.0 fps · 45 ms latency``."""
        status = self._status
        summary = f"{status.fps:.1f} fps"
        if status.latency_ms:
            summary += f" · {status.latency_ms:.0f} ms latency"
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
            # Content-Length lets the browser draw each frame as soon as it has arrived,
            # instead of waiting for the next boundary.
            head = (
                f"--{MJPEG_BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                f"Content-Length: {len(jpeg)}\r\n\r\n"
            )
            yield head.encode() + jpeg + b"\r\n"

    # ------------------------------------------------------------------ capture
    def _open_capture(self) -> bool:
        capture = cv2.VideoCapture(self.source)
        if not capture.isOpened():
            capture.release()
            self._status.camera_connected = False
            self._status.last_error = f"Cannot open camera source {self.display_source!r}"
            return False
        if not self.is_file:
            # Keep the driver's queue short: old frames are worse than dropped ones.
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if isinstance(self.source, int):
                # Ask a local camera for the processing size instead of resizing 1080p.
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.frame_size[0])
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.frame_size[1])
        self._capture = capture
        self._status.camera_connected = True
        self._status.last_error = None
        logger.info("Camera %s connected", self.camera_id)
        return True

    def _release_capture(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def _file_frame_interval(self) -> float:
        assert self._capture is not None
        fps = self._capture.get(cv2.CAP_PROP_FPS) or 25.0
        return 1.0 / min(max(fps, 1.0), 120.0)

    def _read(self) -> tuple[bool, np.ndarray | None]:
        """Read one frame; a driver or decoder error counts as a failed read."""
        assert self._capture is not None
        try:
            ok, frame = self._capture.read()
            if not ok and self.is_file:
                # End of a video file: start again from the first frame.
                self._capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._capture.read()
        except Exception as exc:  # e.g. out of memory while decoding a 4K frame
            logger.warning("Camera %s read failed: %s", self.camera_id, exc)
            self._status.last_error = f"Camera read failed: {type(exc).__name__}"
            return False, None
        return bool(ok), frame if ok else None

    def _capture_loop(self) -> None:
        """Run the capture loop; any unexpected error reconnects instead of ending it."""
        while not self._stop.is_set():
            try:
                self._capture_frames()
            except Exception:
                logger.exception("Camera %s capture error; reconnecting", self.camera_id)
                self._status.last_error = "camera capture error (see logs)"
                self._release_capture()
                self._status.camera_connected = False
                self._stop.wait(self.reconnect_seconds)
        self._release_capture()

    def _capture_frames(self) -> None:
        failures = 0
        next_due = 0.0
        last_read: float | None = None
        interval = 0.0  # smoothed seconds between frames (robust to one quick catch-up read)
        while not self._stop.is_set():
            if self._capture is None:
                if not self._open_capture():
                    logger.warning(
                        "%s; retrying in %.0f s", self._status.last_error, self.reconnect_seconds
                    )
                    self._stop.wait(self.reconnect_seconds)
                    continue
                next_due = time.monotonic()

            ok, frame = self._read()
            if not ok or frame is None:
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

            now = time.monotonic()
            status = self._status
            if last_read is not None:
                interval = _smooth(interval, now - last_read)
                status.capture_fps = 1.0 / max(interval, 1e-6)
            last_read = now
            status.frames_captured += 1
            with self._latest_cond:
                if self._latest is not None and self._latest[0] != self._taken_seq:
                    status.frames_dropped += 1
                seq = self._latest[0] + 1 if self._latest is not None else 1
                self._latest = (seq, frame, now)
                self._latest_cond.notify_all()

            if self.is_file:  # play files in real time, as a camera would deliver them
                # After a stall, catch up by at most one frame rather than reading a
                # burst of frames (a file has no backlog to catch up on).
                frame_interval = self._file_frame_interval()
                next_due = max(next_due + frame_interval, now - frame_interval)
                self._stop.wait(max(0.0, next_due - time.monotonic()))

    # ------------------------------------------------------------------ processing
    def _next_frame(self, last_seq: int) -> tuple[int, np.ndarray, float] | None:
        """Wait briefly for a frame newer than ``last_seq`` and claim it."""
        with self._latest_cond:
            self._latest_cond.wait_for(
                lambda: (
                    self._stop.is_set()
                    or (self._latest is not None and self._latest[0] != last_seq)
                ),
                timeout=0.5,
            )
            if self._stop.is_set() or self._latest is None or self._latest[0] == last_seq:
                return None
            self._taken_seq = self._latest[0]
            return self._latest

    def _process_loop(self) -> None:
        last_seq = 0
        while not self._stop.is_set():
            claimed = self._next_frame(last_seq)
            if claimed is None:
                self._clear_stale_figures()
                continue
            last_seq, frame, captured_at = claimed
            try:
                annotated, events = self.process_frame(frame)
                for event in events:
                    self._submit(event)
                self._publish(annotated, captured_at)
            except Exception:  # keep the worker alive; one bad frame must not stop monitoring
                logger.exception("Error while processing a frame")
                self._status.last_error = "frame processing error (see logs)"

    def _clear_stale_figures(self) -> None:
        """No new frame for a while: the last frame rate and head count no longer hold."""
        status = self._status
        last = status.last_frame_at
        if last is not None and time.monotonic() - last > STALE_SECONDS and status.fps:
            status.fps = status.capture_fps = 0.0
            status.people = 0
            self._frame_interval = 0.0

    def _submit(self, event: PolicyEvent) -> None:
        """Record an event in the background, so disk and database never stall the video."""
        if self._recorder is None:
            self._record(event)
            return
        try:
            self._recorder.submit(self._record, event)
        except RuntimeError:  # shutting down
            self._record(event)

    def _publish(self, frame: np.ndarray, captured_at: float | None = None) -> None:
        ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if not ok:
            return
        now = time.monotonic()
        status = self._status
        if status.last_frame_at is not None:
            self._frame_interval = _smooth(self._frame_interval, now - status.last_frame_at)
            status.fps = 1.0 / max(self._frame_interval, 1e-6)
        if captured_at is not None:
            status.latency_ms = _smooth(status.latency_ms, (now - captured_at) * 1000)
        status.last_frame_at = now
        status.frames_processed += 1
        with self._frame_cond:
            self._jpeg = buffer.tobytes()
            self._frame_seq += 1
            self._frame_cond.notify_all()

    # ------------------------------------------------------------------ analysis
    def _cooldown_ok(self, key: str, now: float) -> bool:
        last = self._cooldowns.get(key)
        if last is not None and now - last < self.cooldown_seconds:
            return False
        self._cooldowns[key] = now
        return True

    def _recognise(
        self, original: np.ndarray, people: list[dict[str, Any]], scale: float, now: float
    ) -> None:
        """Feed finished looks into the evidence and ask for the next few."""
        assert self.recognizer is not None
        asynchronous = self.worker is not None and self.worker.running
        if asynchronous:
            assert self.worker is not None
            for track_id, observation, at in self.worker.drain():
                self.evidence.add(track_id, observation, at)

        wanted: list[tuple[float, int, dict[str, Any]]] = []
        for person in people:
            if asynchronous and self.worker.pending(person["track_id"]):  # type: ignore[union-attr]
                continue
            priority = self.evidence.priority(person["track_id"], now)
            if priority is not None:
                x1, y1, x2, y2 = person["box"]
                wanted.append((priority, (x2 - x1) * (y2 - y1), person))
        wanted.sort(key=lambda item: (item[0], item[1]), reverse=True)

        budget = self.recognitions_per_frame
        for _, _, person in wanted:
            if budget == 0:
                break
            track_id = person["track_id"]
            box = [v * scale for v in person["box"]]
            parts = self.uniform_enabled and self.evidence.leans_male(track_id)
            crops = person_crops(original, box, with_parts=parts)
            if crops is None:
                continue
            budget -= 1
            if asynchronous:
                if not self.worker.submit(RecognitionJob(track_id, crops, now)):  # type: ignore[union-attr]
                    break
            else:
                self.evidence.add(track_id, self.recognizer.observe(crops), now)
        self._status.recognition_ms = self.recognizer.crop_ms

    def _describe(self, track_id: int) -> tuple[str, tuple[int, int, int], bool | None]:
        """Overlay caption, colour and uniform verdict for one person."""
        gender = self.evidence.gender(track_id)
        if gender is None:
            return "Checking", GREY, None
        if gender is Gender.FEMALE:
            return "Woman", VIOLET, None
        uniform = self.evidence.uniform_ok(track_id) if self.uniform_enabled else None
        if uniform is True:
            return "Man · uniform", GREEN, True
        if uniform is False:
            return "Man · no uniform", RED, False
        return "Man", BLUE, None

    def process_frame(
        self, frame: np.ndarray, now: float | None = None
    ) -> tuple[np.ndarray, list[PolicyEvent]]:
        """Analyse one frame. Returns the annotated frame and the events to record.

        ``now`` is the frame time in seconds (monotonic clock by default; the video
        time when evaluating recordings), used for durations and cooldowns.
        """
        now = time.monotonic() if now is None else now
        original = cv2.flip(frame, 1) if self.mirror else frame
        frame = fit_frame(original, self.frame_size)
        h, w = frame.shape[:2]
        scale = original.shape[1] / w

        events: list[PolicyEvent] = []
        people: list[dict[str, Any]] = []

        detections = self.detector.detect(frame)
        if self.head_expansion:
            detections = [expand_upwards(d, self.head_expansion) for d in detections]
        timings = getattr(self.detector, "timings", None)
        if timings is not None:
            self._status.inference_ms = timings.total_ms

        for obj in self.tracker.update(detections):
            x1, y1, x2, y2 = obj["box"]
            x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1:
                continue
            obj["box"] = (x1, y1, x2, y2)
            if self.taxonomy is not None:
                observation = observation_for(self.taxonomy.meaning(obj["class_id"]))
                if observation is None:  # never produced by the detector; defensive
                    continue
                self.evidence.add(obj["track_id"], observation, now)
            people.append(obj)
        self.evidence.forget(self.tracker.active_ids())

        if self.recognizer is not None and people:
            self._recognise(original, people, scale, now)

        for person in people:
            track_id = person["track_id"]
            caption, color, uniform = self._describe(track_id)
            person["gender"] = self.evidence.gender(track_id)
            if uniform is False and self._cooldown_ok(f"uniform_{track_id}", now):
                events.append(
                    PolicyEvent(
                        ViolationType.UNIFORM,
                        f"Man (track {track_id}) not in uniform ({self.uniform_description})",
                        frame,
                        confidence=float(person["conf"]),
                    )
                )
            draw_label(frame, f"#{track_id} {caption}", person["box"], color)

        if self.mixing_enabled:
            camera = CameraModel(w, h, self.camera_hfov_deg, self.person_height_m)
            close, new = self.mixing.update(people, camera, now)
            by_id = {p["track_id"]: p for p in people}
            for pair in close:
                p1, p2 = (by_id[i] for i in pair["track_ids"])
                c1 = ((p1["box"][0] + p1["box"][2]) // 2, (p1["box"][1] + p1["box"][3]) // 2)
                c2 = ((p2["box"][0] + p2["box"][2]) // 2, (p2["box"][1] + p2["box"][3]) // 2)
                cv2.line(frame, c1, c2, RED, 2)
                draw_tag(frame, f"Mixing {pair['distance']:.1f} m", c1, c2)
            for pair in new:
                key = "proximity_{}_{}".format(*pair["track_ids"])
                if not self._cooldown_ok(key, now):
                    continue
                p1, p2 = (by_id[i] for i in pair["track_ids"])
                events.append(
                    PolicyEvent(
                        ViolationType.PROXIMITY,
                        f"Man (track {pair['man']}) and woman (track {pair['woman']}) "
                        f"within {pair['distance']:.1f} m for {pair['seconds']:.0f} s",
                        frame,
                        confidence=float(min(p1["conf"], p2["conf"])),
                    )
                )
        self._status.people = len(people)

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
