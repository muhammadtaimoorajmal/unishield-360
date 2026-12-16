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
written to disk and the database on a background evidence thread: a snapshot, a
close-up of each person and a short clip of the seconds around the event
(:mod:`app.cv.clips`). An event about the same people as a recent one is recorded as a
repeat of it instead of a new event (:mod:`app.cv.incidents`).

Lifecycle: the camera is opened when :meth:`VideoPipeline.start` is called (never at
import time) and is reopened automatically after failures. A video file used as a
source plays at its own frame rate and loops, which is useful for demonstrations.
Each processed frame is JPEG-encoded once and shared with every MJPEG viewer.
"""

from __future__ import annotations

import logging
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.cv.clips import CLIP_SUFFIX, Clip, ClipBuffer, write_clip
from app.cv.detector import Detection
from app.cv.evidence import EvidenceBook
from app.cv.incidents import IncidentBook, Subject
from app.cv.proximity import CameraModel, GenderMixingAnalyzer
from app.cv.recognition import (
    UNIFORM_VIEWS,
    AttributeRecognizer,
    Observation,
    PersonCrops,
    RecognitionJob,
    RecognitionWorker,
    person_crops,
)
from app.cv.sources import mask_source
from app.cv.taxonomy import ClassMeaning, Gender
from app.cv.tracker import ByteTracker
from app.cv.zones import ZoneMap
from app.db.base import utcnow
from app.models import Violation
from app.models.enums import ViolationStatus, ViolationType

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
#: Outline colours of watch and ignore zones.
TEAL, SLATE = (170, 150, 20), (110, 100, 90)
#: Share of a person's box added on every side of their evidence crop.
CROP_MARGIN = 0.12
#: Margin given to one detection of the custom model's policy classes.
CLASS_EVIDENCE = 0.05
#: Free disk space below which clips are no longer written (snapshots still are).
DEFAULT_MIN_FREE_BYTES = 1024**3
#: Seconds between two warnings about low disk space.
LOW_DISK_WARNING_SECONDS = 600.0
#: Recorded events remembered by the evidence thread, so repeats and clips find them.
RECORDED_MEMORY = 512


@dataclass(slots=True)
class PolicyEvent:
    type: ViolationType
    details: str
    frame: np.ndarray
    confidence: float
    #: What happened, as data the web app can put into words in any language, e.g.
    #: ``{"rule": "mixing", "distance_m": 1.4, "seconds": 2.0, "people": [...]}``.
    facts: dict[str, Any] = field(default_factory=dict)
    #: A close-up of each person involved: (role, track id, image).
    crops: list[tuple[str, int, np.ndarray]] = field(default_factory=list)
    #: Identifies the event until it is stored (clips and repeats refer to it).
    key: str = field(default_factory=lambda: uuid.uuid4().hex)
    #: Key of the earlier event about the same people that this one repeats.
    repeat_of: str | None = None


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


@dataclass(frozen=True, slots=True)
class PreviewPerson:
    """How one person in a preview picture is judged."""

    track: int
    #: Box in the preview picture, as shares of its width and height (x1, y1, x2, y2).
    box: tuple[float, float, float, float]
    #: ``man``, ``woman`` or ``unsure`` (from this one look).
    gender: str
    #: ``uniform``, ``no_uniform``, ``not_judged`` (too far away or cut off by the
    #: frame's edge) or ``None`` for anyone who does not look like a man.
    uniform: str | None
    #: Uniform minus the best alternative: how clearly the clothing matches.
    margin: float | None


@dataclass(frozen=True, slots=True)
class Preview:
    """The camera's newest picture, judged by a uniform description not yet saved."""

    jpeg: bytes
    width: int
    height: int
    people: tuple[PreviewPerson, ...]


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


def draw_zones(frame: np.ndarray, zones: ZoneMap) -> None:
    """Outline each zone with its name, so viewers can see which parts are watched."""
    h, w = frame.shape[:2]
    for zone in zones.zones:
        points = np.array([(round(x * w), round(y * h)) for x, y in zone.points], np.int32)
        color = TEAL if zone.kind == "watch" else SLATE
        cv2.polylines(frame, [points], True, color, 1, cv2.LINE_AA)
        if zone.name:
            x, y = points.min(axis=0)
            cv2.putText(
                frame,
                zone.name,
                (int(x) + 4, max(12, int(y) + 14)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.4,
                color,
                1,
                cv2.LINE_AA,
            )


def evidence_crop(image: np.ndarray, box: tuple[float, ...]) -> np.ndarray | None:
    """A close-up of one person (box in ``image`` pixels), with a little margin."""
    h, w = image.shape[:2]
    x1, y1, x2, y2 = box[:4]
    mx, my = (x2 - x1) * CROP_MARGIN, (y2 - y1) * CROP_MARGIN
    left, top = max(0, int(x1 - mx)), max(0, int(y1 - my))
    right, bottom = min(w, int(x2 + mx)), min(h, int(y2 + my))
    if right - left < 2 or bottom - top < 2:
        return None
    return image[top:bottom, left:right].copy()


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
        distance_scale: float = 1.0,
        zones: Iterable[Any] = (),
        track_threshold: float = 0.5,
        recognitions_per_frame: int = 2,
        cooldown_seconds: float = 60.0,
        reconnect_seconds: float = 5.0,
        head_expansion: float = DEFAULT_HEAD_EXPANSION,
        jpeg_quality: int = DEFAULT_JPEG_QUALITY,
        clips_enabled: bool = True,
        clip_pre_seconds: float = 3.0,
        clip_post_seconds: float = 4.0,
        merge_seconds: float = 300.0,
        min_free_bytes: int = DEFAULT_MIN_FREE_BYTES,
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
        #: Correction applied to every estimated distance (site calibration).
        self.distance_scale = distance_scale
        self.zones = ZoneMap(zones)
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
        #: Whether events get a short clip of the seconds around them.
        self.clips_enabled = clips_enabled
        self.clips = ClipBuffer(clip_pre_seconds, clip_post_seconds)
        self.incidents = IncidentBook(window_seconds=merge_seconds)
        self.min_free_bytes = min_free_bytes

        self._cooldowns: dict[str, float] = {}
        # Events stored by the evidence thread (and used only there): key → (violation
        # id, file stem), so a clip or a repeat finds the event it belongs to.
        self._recorded: OrderedDict[str, tuple[int, str]] = OrderedDict()
        self._low_disk_warned = float("-inf")
        # Set when the uniform is described differently: uniform looks taken before
        # the processing thread picks it up (``_uniform_since``) no longer count.
        self._uniform_reset = False
        self._uniform_since = float("-inf")
        # Newest analysed frame (full resolution) and the watched people in it, for
        # previews: (original frame, scale to it, picture size, [(track, box)]).
        self._last_look: (
            tuple[np.ndarray, float, tuple[int, int], list[tuple[int, tuple[int, ...]]]] | None
        ) = None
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
        for clip in self.clips.flush():  # keep what the clips of recent events have so far
            self._submit_clip(clip)
        if self._recorder is not None:
            self._recorder.shutdown(wait=True)  # finish writing events already raised
            self._recorder = None
        self._status.running = False
        self._status.camera_connected = False
        logger.info("Video pipeline stopped (camera=%s)", self.camera_id)

    def configure(
        self,
        *,
        uniform_enabled: bool | None = None,
        mixing_enabled: bool | None = None,
        mixing_distance_m: float | None = None,
        distance_scale: float | None = None,
        zones: Iterable[Any] | None = None,
        camera_hfov_deg: float | None = None,
        mixing_min_seconds: float | None = None,
        uniform_threshold: float | None = None,
        uniform_description: str | None = None,
        reset_uniform: bool = False,
        clips_enabled: bool | None = None,
        merge_seconds: float | None = None,
    ) -> None:
        """Change the camera's rules and zones while it runs (no restart, no lost tracks).

        Each value is swapped in one assignment, which the processing thread picks up
        on its next frame. ``reset_uniform`` discards the uniform looks taken so far
        (the uniform is now described in other words); gender decisions are kept.
        """
        if mixing_min_seconds is not None:
            self.mixing.min_seconds = mixing_min_seconds
        if uniform_threshold is not None:
            self.evidence.uniform_threshold = uniform_threshold
        if uniform_description is not None:
            self.uniform_description = uniform_description
        if reset_uniform:
            self._uniform_reset = True
        if zones is not None:
            self.zones = ZoneMap(zones)
        if camera_hfov_deg is not None:
            self.camera_hfov_deg = camera_hfov_deg
        if distance_scale is not None:
            self.distance_scale = distance_scale
        if mixing_distance_m is not None:
            self.mixing.distance_m = mixing_distance_m
        if uniform_enabled is not None:
            self.uniform_enabled = uniform_enabled
        if mixing_enabled is not None:
            self.mixing_enabled = mixing_enabled
        if clips_enabled is not None:
            self.clips_enabled = clips_enabled
        if merge_seconds is not None:
            self.incidents.window_seconds = merge_seconds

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

    def still_jpeg(self) -> bytes | None:
        """The newest camera picture without overlays, as the pipeline sees it (mirrored
        and resized): the background on which zones are drawn. ``None`` before the first
        frame."""
        with self._latest_cond:
            latest = self._latest
        if latest is None:
            return None
        frame = cv2.flip(latest[1], 1) if self.mirror else latest[1]
        ok, buffer = cv2.imencode(
            ".jpg", fit_frame(frame, self.frame_size), [cv2.IMWRITE_JPEG_QUALITY, 90]
        )
        return buffer.tobytes() if ok else None

    def preview(
        self,
        observe: Callable[[PersonCrops], Observation],
        uniform_threshold: float,
        gender_margin: float = 0.015,
    ) -> Preview | None:
        """Judge the people in the newest analysed frame with ``observe`` (a recogniser
        using a uniform description not yet saved). One look per person, so it shows
        what the description does rather than a final decision. ``None`` before the
        first analysed frame."""
        look = self._last_look
        if look is None:
            return None
        original, scale, (w, h), people = look
        picture = fit_frame(original, self.frame_size)
        ok, buffer = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            return None
        judged: list[PreviewPerson] = []
        for track_id, box in people:
            crops = person_crops(original, [v * scale for v in box], with_parts=True)
            if crops is None:
                continue
            observation = observe(crops)
            if observation.male_margin >= gender_margin:
                gender = "man"
            elif observation.male_margin <= -gender_margin:
                gender = "woman"
            else:
                gender = "unsure"
            uniform: str | None = None
            margin = None
            if gender == "man":
                if observation.views >= UNIFORM_VIEWS and observation.uniform_margin is not None:
                    margin = round(observation.uniform_margin, 4)
                    uniform = "uniform" if margin >= uniform_threshold else "no_uniform"
                else:
                    uniform = "not_judged"
            x1, y1, x2, y2 = box
            judged.append(
                PreviewPerson(
                    track=track_id,
                    box=(round(x1 / w, 4), round(y1 / h, 4), round(x2 / w, 4), round(y2 / h, 4)),
                    gender=gender,
                    uniform=uniform,
                    margin=margin,
                )
            )
        height, width = picture.shape[:2]
        return Preview(buffer.tobytes(), width, height, tuple(judged))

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
                now = time.monotonic()
                for event in events:
                    self._submit(event)
                    if self.clips_enabled and event.repeat_of is None:
                        self.clips.start(event.key, now)
                jpeg = self._publish(annotated, captured_at)
                if jpeg is not None:
                    for clip in self.clips.add(jpeg, now):
                        self._submit_clip(clip)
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

    def _in_background(self, job: Callable[[Any], None], item: Any) -> None:
        """Run ``job`` on the evidence thread, so disk and database never stall the video."""
        if self._recorder is None:
            job(item)
            return
        try:
            self._recorder.submit(job, item)
        except RuntimeError:  # shutting down
            job(item)

    def _submit(self, event: PolicyEvent) -> None:
        self._in_background(self._record, event)

    def _submit_clip(self, clip: Clip) -> None:
        self._in_background(self._save_clip, clip)

    def _publish(self, frame: np.ndarray, captured_at: float | None = None) -> bytes | None:
        """Share the annotated frame with every viewer; returns it as JPEG."""
        ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if not ok:
            return None
        jpeg = buffer.tobytes()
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
            self._jpeg = jpeg
            self._frame_seq += 1
            self._frame_cond.notify_all()
        return jpeg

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
                if at < self._uniform_since:  # judged by the previous uniform wording
                    observation = Observation(
                        observation.male_margin, appearance=observation.appearance
                    )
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
        if self._uniform_reset:
            self._uniform_reset = False
            self._uniform_since = now
            self.evidence.reset_uniform()
        original = cv2.flip(frame, 1) if self.mirror else frame
        frame = fit_frame(original, self.frame_size)
        if frame is original:  # overlays go on a copy: close-ups and previews stay clean
            frame = original.copy()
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

        zones = self.zones  # one rule set for the whole frame, even if it changes meanwhile
        outside: list[dict[str, Any]] = []
        for obj in self.tracker.update(detections):
            x1, y1, x2, y2 = obj["box"]
            x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1:
                continue
            obj["box"] = (x1, y1, x2, y2)
            if not zones.covers(obj["box"], w, h):
                outside.append(obj)
                continue
            if self.taxonomy is not None:
                observation = observation_for(self.taxonomy.meaning(obj["class_id"]))
                if observation is None:  # never produced by the detector; defensive
                    continue
                self.evidence.add(obj["track_id"], observation, now)
            people.append(obj)
        self.evidence.forget(self.tracker.active_ids())
        self.incidents.update(
            [p["track_id"] for p in people] + [o["track_id"] for o in outside], now
        )

        if self.recognizer is not None and people:
            self._recognise(original, people, scale, now)

        if zones:
            draw_zones(frame, zones)
        for person in outside:
            draw_label(frame, f"#{person['track_id']} Not watched", person["box"], GREY)

        def crop(role: str, person: dict[str, Any]) -> list[tuple[str, int, np.ndarray]]:
            image = evidence_crop(original, tuple(v * scale for v in person["box"]))
            return [] if image is None else [(role, person["track_id"], image)]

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
                        facts={"rule": "uniform", "people": [{"role": "man", "track": track_id}]},
                        crops=crop("man", person),
                    )
                )
            draw_label(frame, f"#{track_id} {caption}", person["box"], color)

        if self.mixing_enabled:
            camera = CameraModel(
                w, h, self.camera_hfov_deg, self.person_height_m, scale=self.distance_scale
            )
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
                man, woman = by_id[pair["man"]], by_id[pair["woman"]]
                events.append(
                    PolicyEvent(
                        ViolationType.PROXIMITY,
                        f"Man (track {pair['man']}) and woman (track {pair['woman']}) "
                        f"within {pair['distance']:.1f} m for {pair['seconds']:.0f} s",
                        frame,
                        confidence=float(min(man["conf"], woman["conf"])),
                        facts={
                            "rule": "mixing",
                            "distance_m": round(pair["distance"], 1),
                            "seconds": round(pair["seconds"], 1),
                            "together": pair["together"],
                            "people": [
                                {"role": "man", "track": pair["man"]},
                                {"role": "woman", "track": pair["woman"]},
                            ],
                        },
                        crops=crop("man", man) + crop("woman", woman),
                    )
                )
        self._status.people = len(people)
        self._last_look = (original, scale, (w, h), [(p["track_id"], p["box"]) for p in people])

        for event in events:
            event.repeat_of = self.incidents.observe(
                event.key, event.facts["rule"], self._subjects(event), now
            )
            # Snapshots are taken after all overlays are drawn (a repeat needs none).
            event.frame = frame if event.repeat_of is not None else frame.copy()
        return frame, events

    def _subjects(self, event: PolicyEvent) -> list[Subject]:
        return [
            Subject(p["role"], p["track"], self.evidence.appearance(p["track"]))
            for p in event.facts.get("people", [])
        ]

    def _record(self, event: PolicyEvent) -> None:
        """Store an event: a new one with its evidence, or a repeat of an earlier one."""
        try:
            if event.repeat_of is not None and self._record_repeat(event):
                return
            recorded = self._record_new(event)
            if recorded is not None and event.repeat_of is not None:
                # The earlier event can no longer take repeats (it was reviewed): this
                # one takes its place for the repeats that follow.
                self._remember(event.repeat_of, recorded)
        except Exception:
            logger.exception("Failed to record %s event", event.type.value)

    def _record_new(self, event: PolicyEvent) -> tuple[int, str] | None:
        filename = snapshot_filename(event.type.value)
        stem = Path(filename).stem
        facts = {**event.facts, "people": [dict(p) for p in event.facts.get("people", [])]}
        snapshot: str | None = None
        try:
            self.snapshot_dir.mkdir(parents=True, exist_ok=True)
            if cv2.imwrite(str(self.snapshot_dir / filename), event.frame):
                snapshot = f"{self.snapshot_prefix}/{filename}"
            else:  # e.g. the disk is full: the event is still worth reviewing
                logger.warning("Could not write snapshot %s", filename)
            # A close-up of each person next to the snapshot: "<snapshot>_man.jpg".
            for role, track_id, image in event.crops if snapshot else ():
                name = f"{stem}_{role}.jpg"
                if not cv2.imwrite(str(self.snapshot_dir / name), image):
                    logger.warning("Could not write evidence crop %s", name)
                    continue
                for person in facts["people"]:
                    if person.get("track") == track_id:
                        person["crop"] = f"{self.snapshot_prefix}/{name}"
        except (OSError, cv2.error):
            logger.exception("Could not write the evidence of a %s event", event.type.value)
        if self.session_factory is None:
            return None
        with self.session_factory() as db:
            violation = Violation(
                type=event.type.value,
                camera_id=self.camera_id,
                snapshot_path=snapshot,
                confidence_score=round(event.confidence, 4),
                details=event.details,
                facts=facts or None,
            )
            db.add(violation)
            db.commit()
            recorded = (violation.id, stem)
        self._remember(event.key, recorded)
        logger.info("Recorded %s event: %s", event.type.value, event.details)
        return recorded

    def _record_repeat(self, event: PolicyEvent) -> bool:
        """Count ``event`` as a repeat of the earlier event; ``False`` if that cannot be
        done (the earlier event was reviewed, its evidence deleted or never stored)."""
        assert event.repeat_of is not None
        earlier = self._recorded.get(event.repeat_of)
        if earlier is None or self.session_factory is None:
            return False
        with self.session_factory() as db:
            violation = db.get(Violation, earlier[0])
            if (
                violation is None
                or violation.status != ViolationStatus.PENDING
                or violation.evidence_deleted_at is not None
            ):
                return False
            violation.occurrences = (violation.occurrences or 1) + 1
            violation.last_seen_at = utcnow()
            confidence = round(event.confidence, 4)
            if violation.confidence_score is None or confidence > violation.confidence_score:
                violation.confidence_score = confidence
            db.commit()
            count = violation.occurrences
        self._remember(event.key, earlier)
        logger.info("Event %s seen again (%d times): %s", earlier[0], count, event.details)
        return True

    def _remember(self, key: str, recorded: tuple[int, str]) -> None:
        self._recorded[key] = recorded
        self._recorded.move_to_end(key)
        while len(self._recorded) > RECORDED_MEMORY:
            self._recorded.popitem(last=False)

    def _disk_has_room(self) -> bool:
        try:
            free = shutil.disk_usage(self.snapshot_dir).free
        except OSError:
            return True  # the folder is created with the first snapshot
        if free >= self.min_free_bytes:
            return True
        now = time.monotonic()
        if now - self._low_disk_warned >= LOW_DISK_WARNING_SECONDS:
            self._low_disk_warned = now
            logger.warning(
                "Only %.0f MB free for evidence; clips are paused until space is freed",
                free / 1024**2,
            )
        return False

    def _save_clip(self, clip: Clip) -> None:
        """Write a finished clip next to its event's snapshot and link it to the event."""
        recorded = self._recorded.get(clip.key)
        if recorded is None or len(clip.frames) < 2 or self.session_factory is None:
            return
        violation_id, stem = recorded
        try:
            if not self._disk_has_room():
                return
            name = f"{stem}{CLIP_SUFFIX}"
            if not write_clip(self.snapshot_dir / name, [f for _, f in clip.frames], clip.fps):
                logger.warning("Could not write the clip of event %s", violation_id)
                return
            with self.session_factory() as db:
                violation = db.get(Violation, violation_id)
                if violation is None or violation.evidence_deleted_at is not None:
                    (self.snapshot_dir / name).unlink(missing_ok=True)
                    return
                violation.clip_path = f"{self.snapshot_prefix}/{name}"
                db.commit()
            logger.info("Saved a %.1f s clip of event %s", clip.seconds, violation_id)
        except Exception:
            logger.exception("Failed to save the clip of event %s", violation_id)
