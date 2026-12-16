"""Gender-mixing rule: a man and a woman within a set distance, in metres.

Distances are estimated from a single camera without calibration, using the people
themselves as the scale (a pinhole camera model):

* a person's distance from the camera is ``focal × body height / box height``, with
  an average body height (1.7 m by default) and a focal length from the camera's
  horizontal field of view;
* their sideways position follows from where their feet are in the frame.

When a box is cut off by the edge of the frame (a person close to the camera), its
height understates the body, so its width (shoulders, about 0.5 m) is used instead.
The estimate is good to roughly ±20 % — enough to tell "walking together" (1–2 m)
from "passing on the other side of the road" (10 m) — and per-camera calibration can
refine it later. A pair is flagged only after staying within the distance for
``min_seconds``, so one misplaced box never raises an event.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.cv.taxonomy import Gender

Box = Sequence[float]

#: Typical shoulder-and-arms width of a person seen from the front, in metres.
BODY_WIDTH_M = 0.5
#: Boxes with less height than this many widths are treated as cut off.
MIN_UPRIGHT_RATIO = 1.8
#: A pair may leave the distance (or a detection may be missed) for this long without
#: resetting its timer.
GAP_TOLERANCE_SECONDS = 1.0


def center_distance(box1: Box, box2: Box) -> float:
    """Euclidean distance between the centres of two (x1, y1, x2, y2) boxes, in pixels."""
    cx1, cy1 = (box1[0] + box1[2]) / 2, (box1[1] + box1[3]) / 2
    cx2, cy2 = (box2[0] + box2[2]) / 2, (box2[1] + box2[3]) / 2
    return math.hypot(cx1 - cx2, cy1 - cy2)


@dataclass(frozen=True, slots=True)
class CameraModel:
    width: int
    height: int
    #: Horizontal field of view in degrees (70° suits most webcams and CCTV lenses).
    hfov_deg: float = 70.0
    person_height_m: float = 1.7

    @property
    def focal_px(self) -> float:
        return (self.width / 2) / math.tan(math.radians(self.hfov_deg) / 2)

    def position(self, box: Box) -> tuple[float, float]:
        """Estimated ground position (sideways x, depth z) of a person, in metres."""
        x1, y1, x2, y2 = box[:4]
        w, h = max(x2 - x1, 1.0), max(y2 - y1, 1.0)
        cut_off = (y1 <= 1 or y2 >= self.height - 1) and h < MIN_UPRIGHT_RATIO * w
        depth = self.focal_px * (BODY_WIDTH_M / w if cut_off else self.person_height_m / h)
        sideways = ((x1 + x2) / 2 - self.width / 2) * depth / self.focal_px
        return sideways, depth

    def distance(self, box1: Box, box2: Box) -> float:
        (xa, za), (xb, zb) = self.position(box1), self.position(box2)
        return math.hypot(xa - xb, za - zb)


@dataclass(slots=True)
class PairState:
    since: float
    last_close: float
    distance: float
    flagged: bool = False


@dataclass
class GenderMixingAnalyzer:
    """Find man–woman pairs within ``distance_m`` for at least ``min_seconds``."""

    distance_m: float = 5.0
    min_seconds: float = 1.0
    pairs: dict[tuple[int, int], PairState] = field(default_factory=dict)

    def update(
        self, people: Sequence[dict[str, Any]], camera: CameraModel, now: float
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Feed one frame. ``people`` items need ``track_id``, ``box`` and ``gender``.

        Returns ``(close, new)``: every mixed pair within the distance right now (to
        draw), and the pairs that have just stayed close for ``min_seconds`` (to
        record). A pair is reported as new once; it can be reported again only after
        it has separated.
        """
        close: list[dict[str, Any]] = []
        new: list[dict[str, Any]] = []
        for i, first in enumerate(people):
            for second in people[i + 1 :]:
                if {first.get("gender"), second.get("gender")} != {Gender.MALE, Gender.FEMALE}:
                    continue
                distance = camera.distance(first["box"], second["box"])
                if distance > self.distance_m:
                    continue
                key = tuple(sorted((first["track_id"], second["track_id"])))
                state = self.pairs.get(key)
                if state is None or now - state.last_close > GAP_TOLERANCE_SECONDS:
                    state = self.pairs[key] = PairState(
                        since=now, last_close=now, distance=distance
                    )
                state.last_close, state.distance = now, distance
                man, woman = (first, second) if first["gender"] is Gender.MALE else (second, first)
                pair = {
                    "track_ids": key,
                    "man": man["track_id"],
                    "woman": woman["track_id"],
                    "distance": distance,
                    "seconds": now - state.since,
                }
                close.append(pair)
                if not state.flagged and now - state.since >= self.min_seconds:
                    state.flagged = True
                    new.append(pair)
        # Forget pairs that have been apart for a while, so they can be flagged again.
        for key in [k for k, s in self.pairs.items() if now - s.last_close > 5.0]:
            del self.pairs[key]
        return close, new
