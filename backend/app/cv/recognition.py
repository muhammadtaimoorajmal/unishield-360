"""Person recognition: gender and uniform, from crops of tracked people.

A detector finds *people*; this module decides, per person, the two things the
campus policies need:

* **gender**, for the gender-mixing rule;
* **uniform**, for men only: whether the clothing matches the configured uniform
  (by default a white shirt with black or grey trousers).

Both come from one model, SigLIP (Google, Apache-2.0), used zero-shot: the image
embedding of a crop is compared with the embeddings of short descriptions
("a photo of a man", "a man wearing a white shirt and grey trousers", ...). There is
no fixed list of classes, so an institution describes its own uniform in words and
nothing has to be retrained. Uniform evidence combines three views of the person —
whole body, upper body and lower body — so a white T-shirt under a jacket, or a white
shirt over beige trousers, is not mistaken for the uniform.

Text embeddings for the built-in descriptions ship with the backend
(``data/prompt_bank.npz``); other descriptions need the optional text encoder
(``python scripts/download_models.py text``).

Recognition is slower than detection (tens of milliseconds per crop), so it never
runs on every frame: :class:`RecognitionWorker` takes a few crops per person on a
background thread and the pipeline accumulates the evidence per track
(:mod:`app.cv.evidence`). Live video never waits for it.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.cv.catalog import (
    DOWNLOAD_HINT,
    SIGLIP_TEXT,
    SIGLIP_TOKENIZER,
    SIGLIP_VISION_FP16,
    SIGLIP_VISION_INT8,
)
from app.cv.inference import (
    EngineError,
    InferenceEngine,
    OnnxRuntimeEngine,
    OpenVinoEngine,
    openvino_devices,
)
from app.cv.tokenizer import UnigramTokenizer, canonical_prompt

logger = logging.getLogger(__name__)

PROMPT_BANK_PATH = Path(__file__).with_name("data") / "prompt_bank.npz"
IMAGE_SIZE = 224
EMBEDDING_OUTPUT = "pooler_output"

GENDER_PROMPTS: tuple[str, str] = ("a photo of a man", "a photo of a woman")

DEFAULT_UNIFORM_TOP = "white shirt"
DEFAULT_UNIFORM_BOTTOMS: tuple[str, ...] = ("black trousers", "grey trousers", "dark grey trousers")
#: Other outfits a man may wear, compared against the uniform description.
DEFAULT_OUTFIT_ALTERNATIVES: tuple[str, ...] = (
    "a jacket",
    "a coat",
    "a t-shirt",
    "a hoodie",
    "a sweater",
    "a patterned shirt",
    "jeans",
    "beige trousers",
    "a dark shirt",
    "a blue shirt",
    "shorts",
    "white trousers",
    "brown trousers",
    "a suit",
    # Clothing common on South Asian campuses, so that it is never mistaken for the
    # uniform (a white kameez is not a white shirt).
    "a shalwar kameez",
    "a white shalwar kameez",
    "a kurta",
    "a long tunic",
)
DEFAULT_TOP_ALTERNATIVES: tuple[str, ...] = (
    "a jacket",
    "a coat",
    "a t-shirt with a print",
    "a dark shirt",
    "a blue shirt",
    "a patterned shirt",
    "a hoodie",
    "a sweater",
    "a black t-shirt",
    "a scarf",
    "a long white tunic",
    "a kurta",
    "a kameez",
)
DEFAULT_BOTTOM_ALTERNATIVES: tuple[str, ...] = (
    "blue jeans",
    "beige trousers",
    "brown trousers",
    "white trousers",
    "khaki trousers",
    "shorts",
    "red trousers",
    "loose white shalwar trousers",
    "a long tunic over loose trousers",
)

# Share of the person box (from the top) used for the upper- and lower-body crops.
UPPER_BODY = (0.18, 0.50)
LOWER_BODY = (0.52, 0.85)
#: Smallest person height (pixels in the camera frame) worth recognising.
MIN_CROP_HEIGHT = 96
#: Smallest person height at which clothing is judged; smaller people are too far
#: away for a fair uniform decision and stay undecided. Calibrated on campus phone
#: footage: below about 240 pixels, light grey trousers and white shirts lose the
#: detail that tells them apart from other clothing.
MIN_UNIFORM_HEIGHT = 240
MIN_PART_HEIGHT = 32
#: Share of the frame's width or height within which a box counts as touching its
#: edge (at least 2 pixels). A person cut off by the frame is never judged for
#: uniform: the missing part may be exactly what decides it.
EDGE_SHARE = 0.005
#: Views (whole body, upper body, lower body) a look needs to count as uniform evidence.
UNIFORM_VIEWS = 3


class RecognitionError(RuntimeError):
    """The recogniser cannot be built (model files or prompts missing)."""


def with_article(phrase: str) -> str:
    """``white shirt`` → ``a white shirt``; ``orange shirt`` → ``an orange shirt``."""
    phrase = " ".join(phrase.split())
    first = phrase.split(" ", 1)[0].lower() if phrase else ""
    if first in ("a", "an", "the") or not phrase:
        return phrase
    return ("an " if phrase[0].lower() in "aeiou" else "a ") + phrase


@dataclass(frozen=True)
class UniformPolicy:
    """What counts as the men's uniform, described in words."""

    top: str = DEFAULT_UNIFORM_TOP
    bottoms: tuple[str, ...] = DEFAULT_UNIFORM_BOTTOMS
    outfit_alternatives: tuple[str, ...] = DEFAULT_OUTFIT_ALTERNATIVES
    top_alternatives: tuple[str, ...] = DEFAULT_TOP_ALTERNATIVES
    bottom_alternatives: tuple[str, ...] = DEFAULT_BOTTOM_ALTERNATIVES
    #: Mean similarity margin (uniform minus best alternative) needed to count as
    #: compliant. Calibrated on labelled campus and street footage, where it gave the
    #: fewest errors: compliant men mostly score above +0.01, men in other clothes
    #: mostly below it.
    threshold: float = 0.01

    @property
    def outfit_prompts(self) -> tuple[str, ...]:
        return tuple(f"a man wearing {with_article(self.top)} and {b}" for b in self.bottoms)

    @property
    def outfit_alternative_prompts(self) -> tuple[str, ...]:
        return tuple(f"a man wearing {x}" for x in self.outfit_alternatives)

    @property
    def top_prompts(self) -> tuple[str, ...]:
        return (with_article(self.top), f"a plain {self.top}")

    @property
    def description(self) -> str:
        """Short wording for event details, e.g. ``white shirt with black or grey trousers``."""
        bottoms = [" ".join(b.split()) for b in self.bottoms[:2]]
        if not bottoms:
            return self.top
        if len(bottoms) == 2:
            first, second = (b.rsplit(" ", 1) for b in bottoms)
            if len(first) == 2 and len(second) == 2 and first[1] == second[1]:
                return f"{self.top} with {first[0]} or {second[0]} {first[1]}"
            return f"{self.top} with {bottoms[0]} or {bottoms[1]}"
        return f"{self.top} with {bottoms[0]}"

    def all_prompts(self) -> tuple[str, ...]:
        return (
            *self.outfit_prompts,
            *self.outfit_alternative_prompts,
            *self.top_prompts,
            *self.top_alternatives,
            *self.bottoms,
            *self.bottom_alternatives,
        )


def default_prompts() -> tuple[str, ...]:
    """Every prompt the built-in configuration uses (stored in the prompt bank)."""
    return tuple(dict.fromkeys((*GENDER_PROMPTS, *UniformPolicy().all_prompts())))


# --------------------------------------------------------------------------- text side
class TextEncoder:
    """SigLIP text encoder (optional download), run with ONNX Runtime on the CPU."""

    def __init__(self, model_path: Path, tokenizer_path: Path) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - a core dependency
            raise RecognitionError("ONNX Runtime is not installed") from exc
        self.tokenizer = UnigramTokenizer.from_file(tokenizer_path)
        options = ort.SessionOptions()
        options.log_severity_level = 3
        self._session = ort.InferenceSession(
            str(model_path), sess_options=options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: Iterable[str]) -> np.ndarray:
        vectors = []
        for text in texts:
            ids = np.array([self.tokenizer.encode_padded(text)], np.int64)
            vector = self._session.run([EMBEDDING_OUTPUT], {"input_ids": ids})[0][0]
            vectors.append(vector.astype(np.float32))
        return normalise(np.stack(vectors))


def normalise(vectors: np.ndarray) -> np.ndarray:
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-12)


class PromptBank:
    """Text embeddings by prompt: the shipped bank first, the text encoder otherwise."""

    def __init__(
        self,
        embeddings: dict[str, np.ndarray] | None = None,
        encoder: TextEncoder | None = None,
        encoder_files: tuple[Path, Path] | None = None,
    ) -> None:
        self._embeddings = dict(embeddings or {})
        self._encoder = encoder
        #: Model and tokenizer of a text encoder that is loaded on first use, so the
        #: server never holds it in memory unless a new wording is asked for.
        self._encoder_files = encoder_files
        self._encoder_lock = threading.Lock()

    @classmethod
    def load(cls, path: Path = PROMPT_BANK_PATH, models_dir: Path | None = None) -> PromptBank:
        embeddings: dict[str, np.ndarray] = {}
        if path.exists():
            with np.load(path, allow_pickle=False) as data:
                for text, vector in zip(data["texts"], data["embeddings"], strict=True):
                    embeddings[str(text)] = vector.astype(np.float32)
        files = None
        if models_dir is not None:
            text_model, tokenizer = models_dir / SIGLIP_TEXT, models_dir / SIGLIP_TOKENIZER
            if text_model.exists() and tokenizer.exists():
                files = (text_model, tokenizer)
        return cls(embeddings, encoder_files=files)

    @property
    def can_encode(self) -> bool:
        return self._encoder is not None or self._encoder_files is not None

    def _get_encoder(self) -> TextEncoder | None:
        if self._encoder is None and self._encoder_files is not None:
            with self._encoder_lock:
                if self._encoder is None:
                    logger.info("Loading the SigLIP text encoder for a new uniform wording")
                    self._encoder = TextEncoder(*self._encoder_files)
        return self._encoder

    def has(self, text: str) -> bool:
        """Whether an embedding of ``text`` is at hand (no encoding needed)."""
        return canonical_prompt(text) in self._embeddings

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        keys = [canonical_prompt(t) for t in texts]
        missing = [k for k in dict.fromkeys(keys) if k not in self._embeddings]
        if missing:
            encoder = self._get_encoder()
            if encoder is None:
                raise RecognitionError(
                    "no text embedding for: "
                    + "; ".join(missing)
                    + f". Download the text encoder ({DOWNLOAD_HINT} text) to use "
                    "descriptions other than the built-in ones."
                )
            for key, vector in zip(missing, encoder.encode(missing), strict=True):
                self._embeddings[key] = vector
        return np.stack([self._embeddings[k] for k in keys])

    def save(self, path: Path) -> None:
        texts = sorted(self._embeddings)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            texts=np.array(texts),
            embeddings=np.stack([self._embeddings[t] for t in texts]).astype(np.float32),
        )


# --------------------------------------------------------------------------- image side
def create_image_engine(
    models_dir: Path, device: str = "auto", threads: int = 0
) -> InferenceEngine:
    """The fastest way to run the SigLIP image encoder here.

    An Intel GPU or NPU (OpenVINO) runs the FP16 model; otherwise ONNX Runtime runs
    the 8-bit model on the CPU, which is twice as fast as FP32 there.
    """
    fp16, int8 = models_dir / SIGLIP_VISION_FP16, models_dir / SIGLIP_VISION_INT8
    errors: list[str] = []
    accelerators = [d for d in openvino_devices() if d.split(".")[0] in ("GPU", "NPU")]
    if device in ("auto", "gpu", "npu") and accelerators and fp16.exists():
        try:
            return OpenVinoEngine(
                fp16,
                device=device,
                precision="f16",
                output=EMBEDDING_OUTPUT,
            )
        except EngineError as exc:
            errors.append(f"openvino: {exc}")
    for path in (int8, fp16):
        if path.exists():
            try:
                return OnnxRuntimeEngine(
                    path, device="cpu", threads=threads, output=EMBEDDING_OUTPUT
                )
            except EngineError as exc:
                errors.append(f"onnxruntime ({path.name}): {exc}")
    if not fp16.exists() and not int8.exists():
        raise RecognitionError(
            f"the SigLIP image encoder is not in {models_dir}; run: {DOWNLOAD_HINT}"
        )
    raise RecognitionError("no engine could load the SigLIP image encoder: " + "; ".join(errors))


def image_blob(crops: Sequence[np.ndarray]) -> np.ndarray:
    """Pad each BGR crop to a square (neutral grey), resize to 224 and normalise."""
    blobs = []
    for crop in crops:
        h, w = crop.shape[:2]
        side = max(h, w)
        square = np.full((side, side, 3), 128, np.uint8)
        top, left = (side - h) // 2, (side - w) // 2
        square[top : top + h, left : left + w] = crop
        resized = cv2.resize(square, (IMAGE_SIZE, IMAGE_SIZE), interpolation=cv2.INTER_CUBIC)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32)
        blobs.append(((rgb / 255.0 - 0.5) / 0.5).transpose(2, 0, 1))
    return np.ascontiguousarray(np.stack(blobs), dtype=np.float32)


@dataclass(slots=True)
class PersonCrops:
    whole: np.ndarray
    upper: np.ndarray | None = None
    lower: np.ndarray | None = None
    #: Whether the whole person is inside the frame (not cut off at any edge).
    complete: bool = True


def person_crops(
    frame: np.ndarray, box: Sequence[float], *, with_parts: bool = True
) -> PersonCrops | None:
    """Cut a person (and the upper and lower body) out of a full-resolution frame.

    The body parts are skipped for people too small to judge clothing and for people
    cut off by an edge of the frame, whose clothing is only partly visible.
    """
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = (round(v) for v in box[:4])
    edge_x, edge_y = max(2, round(width * EDGE_SHARE)), max(2, round(height * EDGE_SHARE))
    complete = x1 > edge_x and y1 > edge_y and x2 < width - edge_x and y2 < height - edge_y
    pad_x, pad_y = int((x2 - x1) * 0.04), int((y2 - y1) * 0.02)
    x1, y1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    x2, y2 = min(width, x2 + pad_x), min(height, y2 + pad_y)
    box_h, box_w = y2 - y1, x2 - x1
    if box_h < MIN_CROP_HEIGHT or box_w < 8:
        return None
    crops = PersonCrops(whole=frame[y1:y2, x1:x2].copy(), complete=complete)
    if not with_parts or not complete or box_h < MIN_UNIFORM_HEIGHT:
        return crops

    def part(share: tuple[float, float]) -> np.ndarray | None:
        top, bottom = y1 + int(box_h * share[0]), y1 + int(box_h * share[1])
        return frame[top:bottom, x1:x2].copy() if bottom - top >= MIN_PART_HEIGHT else None

    crops.upper = part(UPPER_BODY)
    crops.lower = part(LOWER_BODY)
    return crops


@dataclass(slots=True)
class Observation:
    """What one look at a person suggests. Margins are cosine-similarity differences."""

    #: ``man`` prompt minus ``woman`` prompt: positive suggests a man.
    male_margin: float
    #: Uniform minus the best alternative, averaged over the views available.
    uniform_margin: float | None = None
    #: Number of views (whole, upper, lower) behind ``uniform_margin``.
    views: int = 0
    #: The whole person's image embedding (unit length): what they look like, used to
    #: tell that a person seen again after losing their track is the same person.
    appearance: np.ndarray | None = None


def margin(embedding: np.ndarray, positives: np.ndarray, negatives: np.ndarray) -> float:
    return float((positives @ embedding).max() - (negatives @ embedding).max())


@dataclass(frozen=True)
class UniformPrompts:
    """Text embeddings of one uniform description: (uniform, alternatives) per view."""

    outfit: tuple[np.ndarray, np.ndarray]
    top: tuple[np.ndarray, np.ndarray]
    bottom: tuple[np.ndarray, np.ndarray]


@dataclass
class AttributeRecognizer:
    """Zero-shot gender and uniform recognition with SigLIP."""

    engine: InferenceEngine
    bank: PromptBank
    policy: UniformPolicy = field(default_factory=UniformPolicy)
    #: Moving average of the time per crop, in milliseconds.
    crop_ms: float = 0.0

    def __post_init__(self) -> None:
        self._gender = self.bank.embed(GENDER_PROMPTS)
        self._uniform = self.prompts_for(self.policy)

    def prompts_for(self, policy: UniformPolicy) -> UniformPrompts:
        """The embeddings of ``policy``'s wording. Raises :class:`RecognitionError` when
        the wording is new and the text encoder is not installed."""
        bank = self.bank
        return UniformPrompts(
            outfit=(
                bank.embed(policy.outfit_prompts),
                bank.embed(policy.outfit_alternative_prompts),
            ),
            top=(bank.embed(policy.top_prompts), bank.embed(policy.top_alternatives)),
            bottom=(bank.embed(policy.bottoms), bank.embed(policy.bottom_alternatives)),
        )

    def set_policy(self, policy: UniformPolicy) -> None:
        """Judge the uniform by a new description from the next look on.

        The embeddings are computed first, so a wording that cannot be encoded leaves
        the current one in place; the swap itself is a single assignment.
        """
        prompts = self.prompts_for(policy)
        self._uniform, self.policy = prompts, policy

    @property
    def label(self) -> str:
        return f"SigLIP · {self.engine.label}"

    def _embed(self, crop: np.ndarray) -> np.ndarray:
        started = time.perf_counter()
        vector = self.engine.run(image_blob([crop]))[0]
        elapsed = (time.perf_counter() - started) * 1000
        self.crop_ms = elapsed if self.crop_ms == 0 else 0.8 * self.crop_ms + 0.2 * elapsed
        return normalise(vector.astype(np.float32))

    def observe(self, crops: PersonCrops, prompts: UniformPrompts | None = None) -> Observation:
        """One look at a person; ``prompts`` judges the uniform by another description
        (a preview) instead of the current one."""
        uniform = prompts or self._uniform
        whole = self._embed(crops.whole)
        male = float(self._gender[0] @ whole - self._gender[1] @ whole)
        margins = [margin(whole, *uniform.outfit)]
        if crops.upper is not None:
            margins.append(margin(self._embed(crops.upper), *uniform.top))
        if crops.lower is not None:
            margins.append(margin(self._embed(crops.lower), *uniform.bottom))
        return Observation(male, float(np.mean(margins)), len(margins), whole)


def build_recognizer(
    models_dir: Path,
    *,
    device: str = "auto",
    threads: int = 0,
    policy: UniformPolicy | None = None,
) -> AttributeRecognizer:
    engine = create_image_engine(models_dir, device=device, threads=threads)
    bank = PromptBank.load(models_dir=models_dir)
    recognizer = AttributeRecognizer(engine, bank, policy or UniformPolicy())
    logger.info("Loaded person recogniser on %s", recognizer.label)
    return recognizer


# --------------------------------------------------------------------------- worker
@dataclass(slots=True)
class RecognitionJob:
    track_id: int
    crops: PersonCrops
    #: Pipeline clock time of the frame the crops come from.
    at: float


class RecognitionWorker:
    """Runs recognition on a background thread so the video never waits for it.

    The queue is short on purpose: when recognition falls behind, new jobs are
    refused (the pipeline tries again on a later frame) instead of piling up.
    """

    def __init__(self, recognizer: AttributeRecognizer, max_pending: int = 4) -> None:
        self.recognizer = recognizer
        self._jobs: queue.Queue[RecognitionJob | None] = queue.Queue(maxsize=max_pending)
        self._results: list[tuple[int, Observation, float]] = []
        self._lock = threading.Lock()
        self._pending: set[int] = set()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._thread = threading.Thread(
            target=self._loop, name="unishield-recognition", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        if self._thread is None:
            return
        with contextlib.suppress(queue.Full):
            self._jobs.put(None, timeout=timeout)
        self._thread.join(timeout)
        self._thread = None

    def pending(self, track_id: int) -> bool:
        with self._lock:
            return track_id in self._pending

    def submit(self, job: RecognitionJob) -> bool:
        with self._lock:
            if job.track_id in self._pending:
                return False
            try:
                self._jobs.put_nowait(job)
            except queue.Full:
                return False
            self._pending.add(job.track_id)
            return True

    def drain(self) -> list[tuple[int, Observation, float]]:
        with self._lock:
            results, self._results = self._results, []
        return results

    def _loop(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            try:
                observation = self.recognizer.observe(job.crops)
            except Exception:
                logger.exception("Recognition failed for track %d", job.track_id)
                observation = None
            with self._lock:
                self._pending.discard(job.track_id)
                if observation is not None:
                    self._results.append((job.track_id, observation, job.at))
