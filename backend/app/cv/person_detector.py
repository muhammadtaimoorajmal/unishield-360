"""General person detector: YOLOX trained on COCO, keeping the ``person`` class.

This is the default detector. It finds people in any setting, clothing or camera
angle; who they are (man or woman) and what they wear is decided afterwards by the
recogniser (:mod:`app.cv.recognition`), on each tracked person.

The model is Megvii's official YOLOX ONNX export (Apache-2.0). Its input is a BGR
image with values 0–255, letterboxed into the top-left corner of a square padded
with grey (114); its output has one row per anchor: box offsets, objectness and 80
class scores, decoded here on the three strides 8, 16 and 32.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

import cv2
import numpy as np

from app.cv.detector import Detection, Timings
from app.cv.inference import EngineError, InferenceEngine, create_engine

logger = logging.getLogger(__name__)

PERSON_CLASS = 0  # COCO class id
STRIDES = (8, 16, 32)
PAD_VALUE = 114
#: Lower bound for boxes passed to the tracker. ByteTrack uses low-score boxes to
#: keep existing tracks alive through occlusion; they never start a new track.
TRACKING_FLOOR = 0.1


def make_grid(input_size: int) -> tuple[np.ndarray, np.ndarray]:
    """Anchor cell offsets and strides for every output row."""
    grids, strides = [], []
    for stride in STRIDES:
        cells = input_size // stride
        ys, xs = np.meshgrid(np.arange(cells), np.arange(cells), indexing="ij")
        grids.append(np.stack((xs, ys), axis=2).reshape(-1, 2))
        strides.append(np.full((cells * cells, 1), stride))
    return np.concatenate(grids).astype(np.float32), np.concatenate(strides).astype(np.float32)


def preprocess(frame: np.ndarray, input_size: int) -> tuple[np.ndarray, float]:
    """Letterbox into the top-left corner (as YOLOX was trained) and build the blob."""
    height, width = frame.shape[:2]
    ratio = min(input_size / height, input_size / width)
    resized_w, resized_h = max(1, round(width * ratio)), max(1, round(height * ratio))
    padded = np.full((input_size, input_size, 3), PAD_VALUE, np.uint8)
    padded[:resized_h, :resized_w] = cv2.resize(
        frame, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR
    )
    blob = padded.transpose(2, 0, 1)[None].astype(np.float32)
    return np.ascontiguousarray(blob), ratio


def decode(
    rows: np.ndarray,
    grid: np.ndarray,
    strides: np.ndarray,
    ratio: float,
    frame_shape: tuple[int, ...],
    score_floor: float,
    nms_iou: float,
    max_detections: int = 100,
) -> list[Detection]:
    """Decode raw rows into person boxes in frame coordinates (after NMS)."""
    scores = rows[:, 4] * rows[:, 5 + PERSON_CLASS]
    keep = scores >= score_floor
    if not keep.any():
        return []
    rows, scores = rows[keep], scores[keep]
    centres = (rows[:, :2] + grid[keep]) * strides[keep]
    sizes = np.exp(np.clip(rows[:, 2:4], -10, 10)) * strides[keep]
    xywh = np.column_stack((centres - sizes / 2, sizes)) / ratio
    indices = cv2.dnn.NMSBoxes(
        xywh.tolist(), scores.tolist(), score_floor, nms_iou, top_k=max_detections
    )
    height, width = frame_shape[:2]
    detections: list[Detection] = []
    for i in np.asarray(indices, dtype=np.intp).reshape(-1):
        x, y, w, h = xywh[i]
        x1, y1 = int(max(0.0, x)), int(max(0.0, y))
        x2, y2 = int(min(float(width), x + w)), int(min(float(height), y + h))
        if x2 - x1 >= 2 and y2 - y1 >= 2:
            detections.append((x1, y1, x2, y2, float(scores[i]), PERSON_CLASS))
    return detections


class YoloxPersonDetector:
    """Detect people; returns ``(x1, y1, x2, y2, score, 0)`` tuples.

    Boxes down to :data:`TRACKING_FLOOR` are returned for the tracker; the tracker
    applies ``confidence`` before it starts a new track.
    """

    #: The general detector has no policy classes (see :mod:`app.cv.taxonomy`).
    taxonomy = None

    def __init__(
        self,
        model_path: Path | str,
        *,
        input_size: int = 416,
        title: str = "YOLOX",
        confidence: float = 0.5,
        nms_iou: float = 0.5,
        engine: str = "auto",
        device: str = "auto",
        threads: int = 0,
        precision: str = "auto",
        inference_engine: InferenceEngine | None = None,
    ) -> None:
        self.model_path = Path(model_path)
        self.input_size = input_size
        self.title = title
        self.confidence = confidence
        self.nms_iou = nms_iou
        self.grid, self.strides = make_grid(input_size)
        self.timings = Timings()
        self.warmup_ms = 0.0
        self.engine: InferenceEngine | None = None

        if inference_engine is None and not self.model_path.exists():
            logger.warning(
                "Person detection model not found at %s; run: python scripts/download_models.py",
                self.model_path,
            )
            return
        try:
            self.engine = inference_engine or create_engine(
                self.model_path, engine, device=device, threads=threads, precision=precision
            )
        except EngineError:
            logger.exception("Failed to load the person detection model %s", self.model_path)
            return
        self._warm_up()
        if self.engine is not None:
            logger.info(
                "Loaded %s person detector on %s (warm-up %.0f ms)",
                self.title,
                self.engine.label,
                self.warmup_ms,
            )

    @property
    def loaded(self) -> bool:
        return self.engine is not None

    @property
    def engine_label(self) -> str:
        return self.engine.label if self.engine is not None else ""

    def _warm_up(self) -> None:
        assert self.engine is not None
        blob = np.zeros((1, 3, self.input_size, self.input_size), np.float32)
        started = time.perf_counter()
        try:
            output = self.engine.run(blob)
        except Exception:
            logger.exception("The person detection model failed its first run")
            self.engine = None
            return
        self.warmup_ms = (time.perf_counter() - started) * 1000
        expected_rows = len(self.grid)
        if output.ndim != 3 or output.shape[1] != expected_rows or output.shape[2] < 6:
            logger.error(
                "Unexpected person model output shape %s (expected (1, %d, 85) for input %d); "
                "detection is disabled",
                output.shape,
                expected_rows,
                self.input_size,
            )
            self.engine = None

    def detect(self, frame: np.ndarray | None) -> list[Detection]:
        if self.engine is None or frame is None:
            return []
        started = time.perf_counter()
        blob, ratio = preprocess(frame, self.input_size)
        prepared = time.perf_counter()
        output = self.engine.run(blob)
        inferred = time.perf_counter()
        detections = decode(
            output[0],
            self.grid,
            self.strides,
            ratio,
            frame.shape,
            min(TRACKING_FLOOR, self.confidence),
            self.nms_iou,
        )
        finished = time.perf_counter()
        self.timings = Timings(
            preprocess_ms=(prepared - started) * 1000,
            inference_ms=(inferred - prepared) * 1000,
            postprocess_ms=(finished - inferred) * 1000,
        )
        return detections
