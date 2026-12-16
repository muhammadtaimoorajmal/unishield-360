"""ByteTrack multi-person tracker.

Implements the association scheme of *ByteTrack: Multi-Object Tracking by
Associating Every Detection Box* (Zhang et al., ECCV 2022), written from the paper:

1. Every track's box is predicted forward with a constant-velocity Kalman filter.
2. High-score detections are matched to tracked and recently lost tracks by IoU.
3. Low-score detections — usually people partly hidden by someone else — are
   matched to the tracks still unmatched, which keeps identities through occlusion
   instead of starting new tracks.
4. New tracks start only from confident detections and are confirmed by a second
   hit; lost tracks are kept for ``max_lost`` frames so a person walking behind a
   pillar keeps the same identity.

Stable identities matter downstream: evidence about a person (gender, uniform) is
accumulated per track, and every event names the tracks involved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.cv.detector import Detection

TrackedObject = dict[str, Any]

# Kalman filter noise, relative to the box height (as in ByteTrack and DeepSORT).
_STD_POSITION = 1.0 / 20
_STD_VELOCITY = 1.0 / 160


def iou_matrix(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Pairwise IoU of two ``(N, 4)`` / ``(M, 4)`` arrays of x1, y1, x2, y2 boxes."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)), np.float32)
    a = boxes_a[:, None, :]
    b = boxes_b[None, :, :]
    inter_w = np.clip(np.minimum(a[..., 2], b[..., 2]) - np.maximum(a[..., 0], b[..., 0]), 0, None)
    inter_h = np.clip(np.minimum(a[..., 3], b[..., 3]) - np.maximum(a[..., 1], b[..., 1]), 0, None)
    inter = inter_w * inter_h
    area_a = (a[..., 2] - a[..., 0]) * (a[..., 3] - a[..., 1])
    area_b = (b[..., 2] - b[..., 0]) * (b[..., 3] - b[..., 1])
    return inter / np.maximum(area_a + area_b - inter, 1e-6)


def greedy_match(iou: np.ndarray, min_iou: float) -> tuple[list[tuple[int, int]], set, set]:
    """Match rows to columns by descending IoU. Returns matches and unmatched indices.

    With the handful of people in a camera view, greedy matching gives the same
    result as the Hungarian algorithm in practice, without a SciPy dependency.
    """
    matches: list[tuple[int, int]] = []
    rows, cols = set(range(iou.shape[0])), set(range(iou.shape[1]))
    if iou.size:
        order = np.dstack(np.unravel_index(np.argsort(-iou, axis=None), iou.shape))[0]
        for r, c in order:
            if iou[r, c] < min_iou:
                break
            if r in rows and c in cols:
                matches.append((int(r), int(c)))
                rows.discard(r)
                cols.discard(c)
    return matches, rows, cols


def _to_xyah(box: np.ndarray) -> np.ndarray:
    w, h = box[2] - box[0], box[3] - box[1]
    return np.array([box[0] + w / 2, box[1] + h / 2, w / max(h, 1e-6), h], np.float64)


def _to_xyxy(state: np.ndarray) -> np.ndarray:
    cx, cy, aspect, h = state[:4]
    w = aspect * h
    return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])


class KalmanBoxFilter:
    """Constant-velocity Kalman filter on (centre x, centre y, aspect ratio, height)."""

    def __init__(self) -> None:
        self.motion = np.eye(8)
        for i in range(4):
            self.motion[i, i + 4] = 1.0
        self.update_matrix = np.eye(4, 8)

    def initiate(self, xyah: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        mean = np.r_[xyah, np.zeros(4)]
        h = xyah[3]
        std = [
            2 * _STD_POSITION * h,
            2 * _STD_POSITION * h,
            1e-2,
            2 * _STD_POSITION * h,
            10 * _STD_VELOCITY * h,
            10 * _STD_VELOCITY * h,
            1e-5,
            10 * _STD_VELOCITY * h,
        ]
        return mean, np.diag(np.square(std))

    def predict(self, mean: np.ndarray, cov: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        h = mean[3]
        std = [_STD_POSITION * h, _STD_POSITION * h, 1e-2, _STD_POSITION * h]
        std += [_STD_VELOCITY * h, _STD_VELOCITY * h, 1e-5, _STD_VELOCITY * h]
        mean = self.motion @ mean
        cov = self.motion @ cov @ self.motion.T + np.diag(np.square(std))
        return mean, cov

    def update(
        self, mean: np.ndarray, cov: np.ndarray, xyah: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        h = mean[3]
        std = [_STD_POSITION * h, _STD_POSITION * h, 1e-1, _STD_POSITION * h]
        projected_cov = self.update_matrix @ cov @ self.update_matrix.T + np.diag(np.square(std))
        gain = np.linalg.solve(projected_cov, (cov @ self.update_matrix.T).T).T
        mean = mean + gain @ (xyah - self.update_matrix @ mean)
        cov = cov - gain @ projected_cov @ gain.T
        return mean, cov


@dataclass(eq=False)
class Track:
    track_id: int
    mean: np.ndarray
    cov: np.ndarray
    box: tuple[int, int, int, int]
    score: float
    class_id: int
    hits: int = 1
    lost_frames: int = 0
    confirmed: bool = False
    #: Detection class ids seen, newest last (used by the custom policy-class model).
    history: list[int] = field(default_factory=list)

    @property
    def predicted_box(self) -> np.ndarray:
        return _to_xyxy(self.mean)


class ByteTracker:
    """Track people across frames; :meth:`update` returns the tracks seen this frame."""

    def __init__(
        self,
        *,
        track_threshold: float = 0.5,
        low_threshold: float = 0.1,
        new_track_threshold: float = 0.6,
        match_iou: float = 0.2,
        low_match_iou: float = 0.5,
        max_lost: int = 30,
    ) -> None:
        self.track_threshold = track_threshold
        self.low_threshold = low_threshold
        self.new_track_threshold = max(new_track_threshold, track_threshold)
        self.match_iou = match_iou
        self.low_match_iou = low_match_iou
        self.max_lost = max_lost
        self.kalman = KalmanBoxFilter()
        self.tracks: list[Track] = []
        #: The id the next new track will get.
        self.next_id = 1
        self.frame_count = 0

    def _new_id(self) -> int:
        value = self.next_id
        self.next_id += 1
        return value

    def reset(self) -> None:
        self.tracks.clear()
        self.next_id = 1
        self.frame_count = 0

    def _apply(self, track: Track, det: Detection) -> None:
        box = np.array(det[:4], np.float64)
        track.mean, track.cov = self.kalman.update(track.mean, track.cov, _to_xyah(box))
        track.box = (int(det[0]), int(det[1]), int(det[2]), int(det[3]))
        track.score = float(det[4])
        track.class_id = int(det[5])
        track.history.append(track.class_id)
        del track.history[:-30]
        track.hits += 1
        track.lost_frames = 0
        if track.hits >= 2:
            track.confirmed = True

    def update(self, detections: list[Detection]) -> list[TrackedObject]:
        self.frame_count += 1
        for track in self.tracks:
            if track.lost_frames > 0:
                # A lost track's height keeps shrinking or growing with its velocity;
                # freeze the size so it can still match when the person reappears.
                track.mean[6:8] = 0
            track.mean, track.cov = self.kalman.predict(track.mean, track.cov)

        high = [d for d in detections if d[4] >= self.track_threshold]
        low = [d for d in detections if self.low_threshold <= d[4] < self.track_threshold]

        confirmed = [t for t in self.tracks if t.confirmed]
        tentative = [t for t in self.tracks if not t.confirmed]
        matched: set[int] = set()

        # 1. Confident detections against confirmed tracks (tracked and lost).
        pool = confirmed
        iou = iou_matrix(
            np.array([t.predicted_box for t in pool]).reshape(-1, 4),
            np.array([d[:4] for d in high], np.float64).reshape(-1, 4),
        )
        pairs, free_tracks, free_high = greedy_match(iou, self.match_iou)
        for r, c in pairs:
            self._apply(pool[r], high[c])
            matched.add(id(pool[r]))

        # 2. Low-score detections against the confirmed tracks still visible last frame.
        remaining = [pool[r] for r in sorted(free_tracks) if pool[r].lost_frames == 0]
        iou = iou_matrix(
            np.array([t.predicted_box for t in remaining]).reshape(-1, 4),
            np.array([d[:4] for d in low], np.float64).reshape(-1, 4),
        )
        for r, c in greedy_match(iou, self.low_match_iou)[0]:
            self._apply(remaining[r], low[c])
            matched.add(id(remaining[r]))

        # 3. Leftover confident detections against tentative tracks (second hit).
        leftovers = [high[c] for c in sorted(free_high)]
        iou = iou_matrix(
            np.array([t.predicted_box for t in tentative]).reshape(-1, 4),
            np.array([d[:4] for d in leftovers], np.float64).reshape(-1, 4),
        )
        pairs, _, free_left = greedy_match(iou, max(self.match_iou, 0.3))
        for r, c in pairs:
            self._apply(tentative[r], leftovers[c])
            matched.add(id(tentative[r]))

        # Unmatched tentative tracks are dropped; confirmed ones become lost.
        survivors: list[Track] = []
        for track in self.tracks:
            if id(track) in matched:
                survivors.append(track)
            elif track.confirmed:
                track.lost_frames += 1
                if track.lost_frames <= self.max_lost:
                    survivors.append(track)
        self.tracks = survivors

        # 4. New tracks from confident unmatched detections. On the very first frame
        # they are confirmed at once, so a scene with people in it shows them at once.
        for c in sorted(free_left):
            det = leftovers[c]
            if det[4] < self.new_track_threshold:
                continue
            box = np.array(det[:4], np.float64)
            mean, cov = self.kalman.initiate(_to_xyah(box))
            self.tracks.append(
                Track(
                    track_id=self._new_id(),
                    mean=mean,
                    cov=cov,
                    box=(int(det[0]), int(det[1]), int(det[2]), int(det[3])),
                    score=float(det[4]),
                    class_id=int(det[5]),
                    confirmed=self.frame_count == 1,
                    history=[int(det[5])],
                )
            )

        return [
            {
                "track_id": t.track_id,
                "box": t.box,
                "conf": t.score,
                "class_id": t.class_id,
            }
            for t in self.tracks
            if t.confirmed and t.lost_frames == 0
        ]

    def active_ids(self) -> set[int]:
        """Ids of every track still kept (visible or briefly lost)."""
        return {t.track_id for t in self.tracks}
