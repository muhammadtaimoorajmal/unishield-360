"""Greedy nearest-centroid multi-object tracker.

A deliberately simple tracker kept from the prototype. It is replaced by ByteTrack
in Module 16.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from typing import Any

from app.cv.detector import Detection

TrackedObject = dict[str, Any]


class CentroidTracker:
    def __init__(self, max_disappeared: int = 30, max_distance: float = 100) -> None:
        self.next_id = 1
        self.objects: OrderedDict[int, dict[str, Any]] = OrderedDict()
        self.disappeared: OrderedDict[int, int] = OrderedDict()
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance

    def _register(self, centroid: tuple[int, int], data: dict[str, Any]) -> None:
        self.objects[self.next_id] = {"centroid": centroid, **data}
        self.disappeared[self.next_id] = 0
        self.next_id += 1

    def _deregister(self, object_id: int) -> None:
        del self.objects[object_id]
        del self.disappeared[object_id]

    def _mark_missing(self, object_id: int) -> None:
        self.disappeared[object_id] += 1
        if self.disappeared[object_id] > self.max_disappeared:
            self._deregister(object_id)

    def _active(self) -> list[TrackedObject]:
        return [
            {
                "track_id": track_id,
                "box": data["box"],
                "conf": data["conf"],
                "class_id": data["class_id"],
            }
            for track_id, data in self.objects.items()
            if self.disappeared[track_id] == 0
        ]

    def update(self, detections: list[Detection]) -> list[TrackedObject]:
        """Associate detections with existing tracks; return tracks seen this frame."""
        if not detections:
            for object_id in list(self.disappeared):
                self._mark_missing(object_id)
            return self._active()

        centroids: list[tuple[int, int]] = []
        inputs: list[dict[str, Any]] = []
        for x1, y1, x2, y2, conf, class_id in detections:
            centroids.append((int((x1 + x2) / 2.0), int((y1 + y2) / 2.0)))
            inputs.append({"box": (x1, y1, x2, y2), "conf": conf, "class_id": class_id})

        if not self.objects:
            for centroid, data in zip(centroids, inputs, strict=True):
                self._register(centroid, data)
            return self._active()

        object_ids = list(self.objects)
        used_rows: set[int] = set()
        used_cols: set[int] = set()

        # Greedy matching: each existing track takes its nearest unclaimed detection.
        for row, object_id in enumerate(object_ids):
            ox, oy = self.objects[object_id]["centroid"]
            best_col, best_dist = -1, float("inf")
            for col, (ix, iy) in enumerate(centroids):
                if col in used_cols:
                    continue
                dist = math.hypot(ox - ix, oy - iy)
                if dist < best_dist and dist < self.max_distance:
                    best_col, best_dist = col, dist
            if best_col != -1:
                self.objects[object_id].update(centroid=centroids[best_col], **inputs[best_col])
                self.disappeared[object_id] = 0
                used_rows.add(row)
                used_cols.add(best_col)

        for row, object_id in enumerate(object_ids):
            if row not in used_rows:
                self._mark_missing(object_id)

        for col in range(len(centroids)):
            if col not in used_cols:
                self._register(centroids[col], inputs[col])

        return self._active()
