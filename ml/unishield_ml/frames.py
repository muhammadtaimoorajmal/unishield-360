"""Frame capture and extraction for building datasets.

Video gives thousands of nearly identical frames. Training or testing on all of
them inflates the dataset without adding information, and a random split then
puts near-copies of the same moment into both training and test data, which
makes scores look better than they are. Extraction therefore keeps a frame only
when it is sharp and visibly different from the last frame kept.

Frame files are named ``<source>__<frame number>.jpg``. The part before ``__``
identifies the source clip, which :mod:`unishield_ml.splitting` uses to keep all
frames of one clip in the same split.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

GROUP_SEPARATOR = "__"


def sharpness(image: np.ndarray) -> float:
    """Variance of the Laplacian: low values mean a blurred frame."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def dhash(image: np.ndarray, size: int = 8) -> int:
    """64-bit difference hash: near-identical images have nearly identical hashes."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    small = cv2.resize(gray, (size + 1, size), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def safe_stem(name: str) -> str:
    """A filesystem- and split-friendly source name (no ``__``, no odd characters)."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.") or "clip"
    return cleaned.replace(GROUP_SEPARATOR, "-")


@dataclass(slots=True)
class ExtractionStats:
    read: int = 0
    considered: int = 0
    kept: int = 0
    blurry: int = 0
    duplicates: int = 0


def extract_frames(
    video: Path,
    out_dir: Path,
    every_seconds: float = 1.0,
    min_sharpness: float = 50.0,
    min_hash_distance: int = 6,
    max_frames: int | None = None,
) -> tuple[list[Path], ExtractionStats]:
    """Save one sharp, non-duplicate frame per ``every_seconds`` of ``video``."""
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise OSError(f"cannot open video {video}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 0.0
    step = max(1, round(fps * every_seconds)) if fps > 0 else 1
    stem = safe_stem(video.stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    stats = ExtractionStats()
    saved: list[Path] = []
    last_hash: int | None = None
    index = -1
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            index += 1
            stats.read += 1
            if index % step:
                continue
            stats.considered += 1
            if sharpness(frame) < min_sharpness:
                stats.blurry += 1
                continue
            frame_hash = dhash(frame)
            if last_hash is not None and hamming(frame_hash, last_hash) < min_hash_distance:
                stats.duplicates += 1
                continue
            last_hash = frame_hash
            path = out_dir / f"{stem}{GROUP_SEPARATOR}{index:06d}.jpg"
            if not cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95]):
                raise OSError(f"cannot write {path}")
            saved.append(path)
            stats.kept += 1
            if max_frames is not None and stats.kept >= max_frames:
                break
    finally:
        capture.release()
    return saved, stats


def capture_frames(
    source: int | str,
    out_dir: Path,
    every_seconds: float = 2.0,
    count: int | None = None,
    duration_seconds: float | None = None,
    session: str | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> list[Path]:
    """Save a frame from a camera every ``every_seconds`` until ``count`` or ``duration``.

    Runs headless (no preview window). Stop early with Ctrl+C; frames saved so far
    are kept. All frames of one call share a session name, so they stay together
    when the dataset is split.
    """
    if count is None and duration_seconds is None:
        raise ValueError("give a frame count or a duration")
    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        raise OSError(f"cannot open camera source {source!r}")
    session = safe_stem(session or time.strftime("capture-%Y%m%d-%H%M%S"))
    out_dir.mkdir(parents=True, exist_ok=True)

    saved: list[Path] = []
    started = clock()
    next_at = started
    failures = 0
    try:
        while True:
            now = clock()
            if duration_seconds is not None and now - started >= duration_seconds:
                break
            if count is not None and len(saved) >= count:
                break
            ok, frame = capture.read()
            if not ok:
                failures += 1
                if failures > 50:
                    raise OSError("the camera stopped delivering frames")
                sleep(0.05)
                continue
            failures = 0
            if now < next_at:
                continue
            path = out_dir / f"{session}{GROUP_SEPARATOR}{len(saved):06d}.jpg"
            if not cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95]):
                raise OSError(f"cannot write {path}")
            saved.append(path)
            logger.info("saved %s", path.name)
            next_at = now + every_seconds
    except KeyboardInterrupt:
        logger.info("stopped by user")
    finally:
        capture.release()
    return saved
