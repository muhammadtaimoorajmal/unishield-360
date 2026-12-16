"""YOLOv8 ONNX person detector.

The network itself runs on an inference engine chosen at start-up (ONNX Runtime,
OpenVINO or OpenCV DNN; see :mod:`app.cv.inference`). Pre-processing matches
Ultralytics exactly (centred letterbox, grey 114 padding, RGB, values scaled to
[0, 1]), so the model sees frames the way it saw its training images.
Post-processing is vectorised with NumPy.

Only the classes that carry a policy role are scored (see :mod:`app.cv.taxonomy`):
a box's class is the best-scoring *policy* class, and boxes whose best policy
score is below the threshold are dropped. Leftover classes in the model can
therefore never produce detections or events.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.cv.inference import EngineError, InferenceEngine, create_engine
from app.cv.model_info import ModelInfo, load_model_info
from app.cv.taxonomy import DEFAULT_CLASS_NAMES, Taxonomy

logger = logging.getLogger(__name__)

# (x1, y1, x2, y2, confidence, class_id) in frame pixel coordinates.
Detection = tuple[int, int, int, int, float, int]

DEFAULT_INPUT_SIZE = 640
LETTERBOX_COLOR = (114, 114, 114)
MAX_DETECTIONS = 300


@dataclass(slots=True)
class Timings:
    """Milliseconds spent in each stage of the last :meth:`PersonDetector.detect` call."""

    preprocess_ms: float = 0.0
    inference_ms: float = 0.0
    postprocess_ms: float = 0.0

    @property
    def total_ms(self) -> float:
        return self.preprocess_ms + self.inference_ms + self.postprocess_ms


def letterbox(
    frame: np.ndarray, size: int = DEFAULT_INPUT_SIZE
) -> tuple[np.ndarray, float, tuple[int, int]]:
    """Resize keeping the aspect ratio and pad to ``size`` x ``size``, centred.

    Returns the padded image, the scale ratio and the (left, top) padding, which
    :func:`unletterbox_boxes` needs to map boxes back to the frame.
    """
    h, w = frame.shape[:2]
    ratio = min(size / h, size / w)
    new_w, new_h = round(w * ratio), round(h * ratio)
    pad_w, pad_h = (size - new_w) / 2, (size - new_h) / 2
    if (new_w, new_h) != (w, h):
        frame = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    top, bottom = round(pad_h - 0.1), round(pad_h + 0.1)
    left, right = round(pad_w - 0.1), round(pad_w + 0.1)
    padded = cv2.copyMakeBorder(
        frame, top, bottom, left, right, cv2.BORDER_CONSTANT, value=LETTERBOX_COLOR
    )
    return padded, ratio, (left, top)


def unletterbox_boxes(
    xywh: np.ndarray, ratio: float, pad: tuple[int, int], frame_shape: tuple[int, ...]
) -> np.ndarray:
    """Convert (cx, cy, w, h) boxes in model input pixels to clipped frame (x1, y1, x2, y2)."""
    h, w = frame_shape[:2]
    left, top = pad
    xyxy = np.empty_like(xywh)
    xyxy[:, 0] = (xywh[:, 0] - xywh[:, 2] / 2 - left) / ratio
    xyxy[:, 1] = (xywh[:, 1] - xywh[:, 3] / 2 - top) / ratio
    xyxy[:, 2] = (xywh[:, 0] + xywh[:, 2] / 2 - left) / ratio
    xyxy[:, 3] = (xywh[:, 1] + xywh[:, 3] / 2 - top) / ratio
    xyxy[:, [0, 2]] = np.clip(xyxy[:, [0, 2]], 0, w)
    xyxy[:, [1, 3]] = np.clip(xyxy[:, [1, 3]], 0, h)
    return xyxy


class PersonDetector:
    def __init__(
        self,
        model_path: Path | str,
        confidence_threshold: float = 0.4,
        nms_iou_threshold: float = 0.4,
        max_detections: int = MAX_DETECTIONS,
        *,
        engine: str = "auto",
        device: str = "auto",
        threads: int = 0,
        precision: str = "auto",
        inference_engine: InferenceEngine | None = None,
    ) -> None:
        self.model_path = Path(model_path)
        self.confidence_threshold = confidence_threshold
        self.nms_iou_threshold = nms_iou_threshold
        self.max_detections = max_detections
        self.info = ModelInfo(class_names=DEFAULT_CLASS_NAMES)
        self.taxonomy = Taxonomy(DEFAULT_CLASS_NAMES)
        self.input_size = DEFAULT_INPUT_SIZE
        self.engine: InferenceEngine | None = None
        self.timings = Timings()
        #: Milliseconds the first (warm-up) inference took when the model was loaded.
        self.warmup_ms = 0.0
        self._policy_columns = np.array([], dtype=np.intp)
        self._checked_output = False

        if not self.model_path.exists():
            logger.warning(
                "Model not found at %s. Run `python scripts/download_models.py custom` from the "
                "repository root. Detection is disabled until the model is available.",
                self.model_path,
            )
            return

        self.info = load_model_info(self.model_path, DEFAULT_CLASS_NAMES)
        self.taxonomy = Taxonomy(self.info.class_names)
        if self.info.input_size and self.info.input_size[0] == self.info.input_size[1]:
            self.input_size = self.info.input_size[0]
        self._policy_columns = np.array(self.taxonomy.policy_class_ids, dtype=np.intp)
        logger.info("Model classes: %s", self.taxonomy.describe())
        if self.taxonomy.missing_roles:
            logger.warning(
                "The model has no class for: %s. Those detections cannot be made.",
                ", ".join(role.value for role in self.taxonomy.missing_roles),
            )

        try:
            self.engine = inference_engine or create_engine(
                self.model_path, engine, device=device, threads=threads, precision=precision
            )
        except EngineError:
            logger.exception("Failed to load the detection model %s", self.model_path)
            return
        self._warm_up()
        if self.engine is None:
            return
        logger.info(
            "Loaded detection model %s on %s (warm-up %.0f ms)",
            self.model_path.name,
            self.engine.label,
            self.warmup_ms,
        )

    @property
    def loaded(self) -> bool:
        return self.engine is not None

    @property
    def engine_label(self) -> str:
        """Engine and device, e.g. ``onnxruntime · CPU``; empty when no model is loaded."""
        return self.engine.label if self.engine is not None else ""

    def _warm_up(self) -> None:
        """Run one blank frame so the first camera frame is not slow, and check the output.

        Engines allocate memory and compile kernels on their first run (GPUs most of
        all). Checking the output shape here reports a model/metadata mismatch at
        start-up rather than on the first frame.
        """
        assert self.engine is not None
        blob = np.zeros((1, 3, self.input_size, self.input_size), np.float32)
        started = time.perf_counter()
        try:
            output = self.engine.run(blob)
        except Exception:
            logger.exception("The detection model failed its first run; detection is disabled")
            self.engine = None
            return
        self.warmup_ms = (time.perf_counter() - started) * 1000
        if output.ndim != 3 or output.shape[0] != 1 or output.shape[1] < 5:
            logger.error(
                "Unexpected model output shape %s (expected (1, 4 + classes, boxes)); "
                "detection is disabled",
                output.shape,
            )
            self.engine = None
            return
        self._check_output(output.shape[1])

    def _check_output(self, num_columns: int) -> None:
        self._checked_output = True
        model_classes = num_columns - 4
        if model_classes != len(self.taxonomy):
            logger.error(
                "Model outputs %d classes but its metadata names %d; "
                "detections are disabled until the model and its class names agree",
                model_classes,
                len(self.taxonomy),
            )
            self._policy_columns = np.array([], dtype=np.intp)

    def detect(self, frame: np.ndarray | None) -> list[Detection]:
        """Run detection on a BGR frame and return policy-class boxes in frame coordinates."""
        if self.engine is None or frame is None:
            return []

        started = time.perf_counter()
        padded, ratio, pad = letterbox(frame, self.input_size)
        blob = cv2.dnn.blobFromImage(padded, 1 / 255.0, swapRB=True, crop=False)
        preprocessed = time.perf_counter()

        output = self.engine.run(blob)
        inferred = time.perf_counter()

        # YOLOv8 output: (1, 4 + classes, anchors) -> rows of [cx, cy, w, h, scores...]
        rows = output[0].T
        if not self._checked_output:
            self._check_output(rows.shape[1])
        detections = self.postprocess(rows, ratio, pad, frame.shape)
        finished = time.perf_counter()

        self.timings = Timings(
            preprocess_ms=(preprocessed - started) * 1000,
            inference_ms=(inferred - preprocessed) * 1000,
            postprocess_ms=(finished - inferred) * 1000,
        )
        return detections

    def postprocess(
        self,
        rows: np.ndarray,
        ratio: float,
        pad: tuple[int, int],
        frame_shape: tuple[int, ...],
    ) -> list[Detection]:
        """Decode raw model rows ``[cx, cy, w, h, score_0, ...]`` into detections."""
        if self._policy_columns.size == 0:
            return []
        scores = rows[:, 4 + self._policy_columns]
        best = scores.argmax(axis=1)
        confidence = scores[np.arange(scores.shape[0]), best]
        keep = confidence > self.confidence_threshold
        if not keep.any():
            return []

        confidence = confidence[keep]
        class_ids = self._policy_columns[best[keep]]
        xyxy = unletterbox_boxes(rows[keep, :4].astype(np.float32), ratio, pad, frame_shape)

        # Class-agnostic NMS: one person carries exactly one role.
        boxes_xywh = np.column_stack((xyxy[:, :2], xyxy[:, 2:] - xyxy[:, :2]))
        indices = cv2.dnn.NMSBoxes(
            boxes_xywh.tolist(),
            confidence.tolist(),
            self.confidence_threshold,
            self.nms_iou_threshold,
            top_k=self.max_detections,
        )
        detections: list[Detection] = []
        for i in np.asarray(indices, dtype=np.intp).reshape(-1):
            x1, y1, x2, y2 = xyxy[i]
            if x2 - x1 < 1 or y2 - y1 < 1:
                continue
            detections.append(
                (int(x1), int(y1), int(x2), int(y2), float(confidence[i]), int(class_ids[i]))
            )
        return detections
