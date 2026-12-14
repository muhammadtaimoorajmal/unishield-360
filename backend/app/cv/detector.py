"""YOLOv8 ONNX detector run through OpenCV DNN."""

from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np

from app.cv.classes import MODEL_CLASS_NAMES

logger = logging.getLogger(__name__)

# (x1, y1, x2, y2, confidence, class_id)
Detection = tuple[int, int, int, int, float, int]

INPUT_SIZE = 640
HEAD_EXPANSION_RATIO = 0.45


class PersonDetector:
    def __init__(
        self,
        model_path: Path | str,
        confidence_threshold: float = 0.4,
        nms_iou_threshold: float = 0.4,
    ) -> None:
        self.model_path = Path(model_path)
        self.confidence_threshold = confidence_threshold
        self.nms_iou_threshold = nms_iou_threshold
        self.class_names = MODEL_CLASS_NAMES
        self.net: cv2.dnn.Net | None = None
        self._checked_output = False

        if not self.model_path.exists():
            logger.warning(
                "Model not found at %s. Run `python scripts/download_weights.py` from the "
                "repository root. Detection is disabled until the model is available.",
                self.model_path,
            )
            return
        try:
            self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            logger.info("Loaded detection model %s", self.model_path.name)
        except cv2.error:
            logger.exception("Failed to load ONNX model %s", self.model_path)

    @property
    def loaded(self) -> bool:
        return self.net is not None

    def detect(self, frame: np.ndarray | None) -> list[Detection]:
        """Run detection on a BGR frame and return boxes in frame coordinates."""
        if self.net is None or frame is None:
            return []

        h, w = frame.shape[:2]
        # Pad to a square canvas (top-left aligned) to preserve the aspect ratio.
        length = max(h, w)
        canvas = np.zeros((length, length, 3), np.uint8)
        canvas[0:h, 0:w] = frame
        scale = length / INPUT_SIZE

        blob = cv2.dnn.blobFromImage(
            canvas, 1 / 255.0, (INPUT_SIZE, INPUT_SIZE), swapRB=True, crop=False
        )
        self.net.setInput(blob)
        outputs = self.net.forward()

        # YOLOv8 ONNX output: (1, 4 + num_classes, 8400) -> rows of [cx, cy, w, h, scores...]
        rows = cv2.transpose(outputs[0])
        if not self._checked_output:
            self._checked_output = True
            if rows.shape[1] - 4 != len(self.class_names):
                logger.warning(
                    "Model outputs %d classes but %d class names are configured",
                    rows.shape[1] - 4,
                    len(self.class_names),
                )

        boxes: list[list[int]] = []
        scores: list[float] = []
        class_ids: list[int] = []
        for row in rows:
            # minMaxLoc treats a 1-D array as a column vector: the location is
            # (0, index). The prototype read element [0] and so always got class 0
            # (audit item A-22).
            _, max_score, _, max_loc = cv2.minMaxLoc(row[4:])
            if max_score > self.confidence_threshold:
                cx, cy, bw, bh = row[0], row[1], row[2], row[3]
                boxes.append(
                    [
                        int((cx - bw / 2) * scale),
                        int((cy - bh / 2) * scale),
                        int(bw * scale),
                        int(bh * scale),
                    ]
                )
                scores.append(float(max_score))
                class_ids.append(int(max_loc[1]))

        indices = cv2.dnn.NMSBoxes(boxes, scores, self.confidence_threshold, self.nms_iou_threshold)

        detections: list[Detection] = []
        for i in np.array(indices).flatten():
            x, y, bw, bh = boxes[i]
            # The prototype expands boxes upwards to include the head.
            head = int(bh * HEAD_EXPANSION_RATIO)
            detections.append(
                (
                    max(0, x),
                    max(0, y - head),
                    min(w, x + bw),
                    min(h, y + bh),
                    scores[i],
                    class_ids[i],
                )
            )
        return detections
