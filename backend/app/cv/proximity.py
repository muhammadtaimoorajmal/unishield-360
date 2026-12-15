"""Pixel-distance proximity rule between tracked individuals.

Limitations (addressed in Module 13): distances are measured between box centres in
image pixels, with no camera calibration, depth, zones or minimum duration. A flag
means "two boxes are close in the image", which is not evidence of an interaction.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from app.cv.taxonomy import Gender

Box = Sequence[float]


def center_distance(box1: Box, box2: Box) -> float:
    """Euclidean distance between the centres of two (x1, y1, x2, y2) boxes."""
    cx1, cy1 = (box1[0] + box1[2]) / 2, (box1[1] + box1[3]) / 2
    cx2, cy2 = (box2[0] + box2[2]) / 2, (box2[1] + box2[3]) / 2
    return math.hypot(cx1 - cx2, cy1 - cy2)


class GenderProximityAnalyzer:
    def __init__(self, proximity_threshold_pixels: float = 100) -> None:
        self.proximity_threshold = proximity_threshold_pixels

    def analyze(self, tracked: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return a flag for every male/female pair closer than the threshold.

        ``tracked`` items need ``track_id``, ``box`` and ``gender``. Items whose gender
        is not inferred (``None``) never form a pair.
        """
        flags: list[dict[str, Any]] = []
        for i, first in enumerate(tracked):
            for second in tracked[i + 1 :]:
                if {first.get("gender"), second.get("gender")} != {Gender.MALE, Gender.FEMALE}:
                    continue
                distance = center_distance(first["box"], second["box"])
                if distance < self.proximity_threshold:
                    flags.append(
                        {
                            "track_ids": (first["track_id"], second["track_id"]),
                            "distance": distance,
                            "reason": "Male/Female close proximity detected",
                        }
                    )
        return flags
