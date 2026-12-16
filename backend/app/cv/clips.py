"""Short evidence clips: a few seconds of video before and after each event.

A snapshot shows one moment; a clip shows what led up to the event and what happened
next (two people walking together, a man turning round), which is often what a
reviewer needs to decide. The processing thread hands every annotated frame it has
already JPEG-encoded for the live stream to a :class:`ClipBuffer`, which keeps the
last few seconds at a modest frame rate, so recording costs no extra encoding on the
video path. When an event is raised, the buffer starts a clip with those seconds and
keeps adding frames until the clip is long enough; the finished clip is written to a
WebM file (VP8, which every current browser plays) on the background evidence thread.
"""

from __future__ import annotations

import logging
import os
import tempfile
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

#: Frames per second kept for clips: smooth enough to follow people, small on disk.
CLIP_FPS = 10.0
#: Target bit rate of a clip: about 0.5 MB for seven seconds at the processing size.
CLIP_BITRATE = 600_000
CLIP_FOURCC = "VP80"
CLIP_SUFFIX = ".webm"
#: Clips collected at the same time per camera; events beyond it keep their snapshot.
MAX_ACTIVE_CLIPS = 3


@dataclass(slots=True)
class Clip:
    """Frames of one event's clip: (monotonic time, JPEG bytes)."""

    key: str
    frames: list[tuple[float, bytes]] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return self.frames[-1][0] - self.frames[0][0] if len(self.frames) > 1 else 0.0

    @property
    def fps(self) -> float:
        """The clip's real frame rate (a slow camera delivers fewer frames)."""
        if len(self.frames) < 2 or self.seconds <= 0:
            return CLIP_FPS
        return min(CLIP_FPS, max(1.0, (len(self.frames) - 1) / self.seconds))


class ClipBuffer:
    """The last few seconds of a camera's annotated video, and the clips being collected.

    Used by the processing thread only. ``pre_seconds`` of video come before the
    event and ``post_seconds`` after it.
    """

    def __init__(
        self,
        pre_seconds: float = 3.0,
        post_seconds: float = 4.0,
        fps: float = CLIP_FPS,
        max_active: int = MAX_ACTIVE_CLIPS,
    ) -> None:
        self.pre_seconds = max(0.0, pre_seconds)
        self.post_seconds = max(0.0, post_seconds)
        self.min_interval = 0.9 / fps if fps > 0 else 0.0
        self.max_active = max(1, max_active)
        self._recent: deque[tuple[float, bytes]] = deque()
        self._active: list[tuple[float, Clip]] = []  # (end time, clip)
        self._last_kept = float("-inf")

    @property
    def active(self) -> int:
        return len(self._active)

    def add(self, jpeg: bytes, at: float) -> list[Clip]:
        """Offer the newest frame; returns the clips that are now complete."""
        if at - self._last_kept >= self.min_interval:
            self._last_kept = at
            frame = (at, jpeg)
            self._recent.append(frame)
            while self._recent and at - self._recent[0][0] > self.pre_seconds:
                self._recent.popleft()
            for _, clip in self._active:
                clip.frames.append(frame)
        finished = [clip for end, clip in self._active if at >= end]
        if finished:
            self._active = [(end, clip) for end, clip in self._active if at < end]
        return finished

    def start(self, key: str, at: float) -> bool:
        """Begin a clip for an event raised at ``at``; ``False`` when too many are open."""
        if len(self._active) >= self.max_active:
            return False
        # Frames older than the lead-in (the camera stalled meanwhile) are left out.
        lead_in = [frame for frame in self._recent if at - frame[0] <= self.pre_seconds]
        self._active.append((at + self.post_seconds, Clip(key, lead_in)))
        return True

    def flush(self) -> list[Clip]:
        """Every clip still being collected, as far as it got (the camera is stopping)."""
        clips = [clip for _, clip in self._active if clip.frames]
        self._active = []
        return clips

    def reset(self) -> None:
        """Forget the recent video (the camera reconnected: it is no longer continuous)."""
        self._recent.clear()


def _writer(path: Path, fps: float, size: tuple[int, int]) -> cv2.VideoWriter:
    params: list[int] = []
    bitrate = getattr(cv2, "VIDEOWRITER_PROP_BITRATE", None)
    if bitrate is not None:
        params = [bitrate, CLIP_BITRATE]
    fourcc = cv2.VideoWriter_fourcc(*CLIP_FOURCC)
    return cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, fourcc, fps, size, params)


def write_clip(path: Path, frames: list[bytes], fps: float = CLIP_FPS) -> bool:
    """Write JPEG ``frames`` to a WebM file at ``path``. Returns whether it worked.

    The file appears complete or not at all: it is written under a temporary name
    first. Frames of another size (the camera changed resolution) are scaled.
    """
    images = (cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) for data in frames)
    first = next((image for image in images if image is not None), None)
    if first is None:
        return False
    h, w = first.shape[:2]
    # VP8 needs even dimensions.
    size = (w - w % 2, h - h % 2)
    partial = path.with_name(f"{path.stem}.partial{CLIP_SUFFIX}")
    writer = _writer(partial, fps, size)
    try:
        if not writer.isOpened():
            return False
        written = 0
        for image in (first, *images):
            if image is None:
                continue
            if (image.shape[1], image.shape[0]) != size:
                image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
            writer.write(image)
            written += 1
    finally:
        writer.release()
    try:
        if written == 0 or not partial.is_file() or partial.stat().st_size == 0:
            partial.unlink(missing_ok=True)
            return False
        os.replace(partial, path)
    except OSError:
        logger.exception("Could not finish clip %s", path.name)
        partial.unlink(missing_ok=True)
        return False
    return True


@lru_cache(maxsize=1)
def clip_encoder_available() -> bool:
    """Whether this server's OpenCV can write WebM clips (checked once, on a tiny clip)."""
    frame = cv2.imencode(".jpg", np.zeros((16, 16, 3), np.uint8))[1].tobytes()
    with tempfile.TemporaryDirectory(prefix="unishield-clip-") as folder:
        try:
            ok = write_clip(Path(folder) / f"check{CLIP_SUFFIX}", [frame, frame], CLIP_FPS)
        except cv2.error:
            ok = False
    if not ok:
        logger.warning("This server cannot write WebM clips; events keep their snapshots only")
    return ok
