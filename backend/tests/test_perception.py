"""General perception: person detector, tracker evidence, recogniser and scenarios."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.core.config import REPO_ROOT, Settings
from app.cv import catalog, scenarios
from app.cv.__main__ import main as cv_main
from app.cv.evidence import EvidenceBook
from app.cv.factory import (
    build_recognizer_or_none,
    missing_model_files,
    required_model_files,
    uniform_policy,
)
from app.cv.inference import InferenceEngine
from app.cv.person_detector import YoloxPersonDetector, decode, make_grid, preprocess
from app.cv.pipeline import VideoPipeline, fit_frame
from app.cv.recognition import (
    GENDER_PROMPTS,
    PROMPT_BANK_PATH,
    AttributeRecognizer,
    Observation,
    PersonCrops,
    PromptBank,
    RecognitionError,
    RecognitionJob,
    RecognitionWorker,
    UniformPolicy,
    create_image_engine,
    default_prompts,
    image_blob,
    person_crops,
    with_article,
)
from app.cv.taxonomy import Gender
from app.cv.tokenizer import UnigramTokenizer, canonical_prompt
from tests.conftest import MODELS_DIR

TOKENIZER = MODELS_DIR / catalog.SIGLIP_TOKENIZER
requires_general_models = pytest.mark.skipif(
    not (MODELS_DIR / catalog.PERSON_MODELS["yolox-tiny"].path).exists()
    or not (MODELS_DIR / catalog.SIGLIP_VISION_INT8).exists(),
    reason="general models not downloaded (python scripts/download_models.py)",
)


# --------------------------------------------------------------------------- YOLOX
def test_grid_covers_every_anchor() -> None:
    grid, strides = make_grid(416)
    assert grid.shape == (52 * 52 + 26 * 26 + 13 * 13, 2)
    assert strides[0, 0] == 8 and strides[-1, 0] == 32
    assert grid[52 * 52 - 1].tolist() == [51, 51]


def test_preprocess_letterboxes_into_the_top_left_corner() -> None:
    frame = np.full((480, 640, 3), 200, np.uint8)
    blob, ratio = preprocess(frame, 416)
    assert blob.shape == (1, 3, 416, 416) and blob.dtype == np.float32
    assert ratio == pytest.approx(0.65)
    assert blob[0, :, 0, 0].tolist() == [200, 200, 200]  # image, unscaled 0-255
    assert blob[0, :, 415, 0].tolist() == [114, 114, 114]  # padding below


def _yolox_rows(grid: np.ndarray, entries: list[tuple[int, float, float, float]]) -> np.ndarray:
    """Raw rows with ``(anchor index, objectness, person score, other score)``."""
    rows = np.zeros((len(grid), 85), np.float32)
    rows[:, 2:4] = np.log(4.0)  # 4 strides wide and high
    for index, objectness, person, other in entries:
        rows[index, 4] = objectness
        rows[index, 5] = person
        rows[index, 6] = other
    return rows


def test_decode_keeps_people_and_applies_threshold_and_nms() -> None:
    grid, strides = make_grid(416)
    rows = _yolox_rows(
        grid,
        [
            (10 * 52 + 10, 0.9, 0.95, 0.0),  # person at cell (10, 10), stride 8
            (10 * 52 + 11, 0.8, 0.9, 0.0),  # overlapping duplicate
            (30 * 52 + 30, 0.9, 0.05, 0.9),  # a car, not a person
            (40 * 52 + 40, 0.3, 0.2, 0.0),  # too weak (0.06)
        ],
    )
    detections = decode(rows, grid, strides, 1.0, (416, 416, 3), 0.1, 0.5)
    assert len(detections) == 1
    x1, y1, x2, y2, score, class_id = detections[0]
    assert (x1, y1, x2, y2) == (64, 64, 96, 96)
    assert score == pytest.approx(0.855)
    assert class_id == 0


class FakeEngine(InferenceEngine):
    name, device = "fake", "CPU"

    def __init__(self, output: np.ndarray) -> None:
        self.output = output
        self.calls = 0

    def run(self, blob: np.ndarray) -> np.ndarray:
        self.calls += 1
        return self.output


def test_person_detector_with_an_engine() -> None:
    grid, _ = make_grid(416)
    rows = _yolox_rows(grid, [(10 * 52 + 10, 0.9, 0.95, 0.0)])
    detector = YoloxPersonDetector(
        "unused.onnx", title="YOLOX-test", inference_engine=FakeEngine(rows[None])
    )
    assert detector.loaded and detector.engine_label == "fake · CPU"
    frame = np.zeros((832, 832, 3), np.uint8)  # twice the input size
    (detection,) = detector.detect(frame)
    assert detection[:4] == (128, 128, 192, 192)
    assert detector.timings.total_ms > 0
    assert detector.taxonomy is None


def test_person_detector_rejects_a_model_with_the_wrong_output(caplog) -> None:
    detector = YoloxPersonDetector(
        "unused.onnx", inference_engine=FakeEngine(np.zeros((1, 100, 85), np.float32))
    )
    assert not detector.loaded
    assert "Unexpected person model output shape" in caplog.text
    assert detector.detect(np.zeros((10, 10, 3), np.uint8)) == []


def test_person_detector_without_model_is_disabled(tmp_path: Path, caplog) -> None:
    detector = YoloxPersonDetector(tmp_path / "missing.onnx")
    assert not detector.loaded
    assert "download_models.py" in caplog.text


@requires_general_models
def test_real_person_detector_loads_and_runs() -> None:
    spec = catalog.PERSON_MODELS["yolox-tiny"]
    detector = YoloxPersonDetector(MODELS_DIR / spec.path, input_size=spec.input_size)
    assert detector.loaded
    assert detector.detect(np.zeros((480, 640, 3), np.uint8)) == []


# --------------------------------------------------------------------------- tokenizer
def test_canonical_prompt() -> None:
    assert canonical_prompt("  A  White Shirt, and  GREY trousers! ") == (
        "a white shirt and grey trousers"
    )
    assert canonical_prompt("a man's t-shirt") == "a man's t-shirt"


def test_unigram_picks_the_most_probable_segmentation() -> None:
    vocab = [
        ("<pad>", 0.0),
        ("</s>", 0.0),
        ("<unk>", 0.0),
        ("▁", -2.0),
        ("▁white", -3.0),
        ("▁wh", -2.0),
        ("ite", -2.0),
        ("▁shirt", -3.0),
        ("s", -1.0),
    ]
    tokenizer = UnigramTokenizer(vocab, unk_id=2, eos_id=1)
    assert tokenizer.encode("White shirts") == [4, 7, 8, 1]  # one piece beats two
    assert tokenizer.encode("white #") == [4, 1]  # punctuation is removed
    assert tokenizer.encode("whitezz") == [4, 2, 1]  # unknown run -> one <unk>
    padded = tokenizer.encode_padded("white", length=5)
    assert padded == [4, 1, 1, 1, 1]


@pytest.mark.skipif(not TOKENIZER.exists(), reason="text bundle not downloaded")
def test_real_tokenizer_matches_the_reference_encoding() -> None:
    tokenizer = UnigramTokenizer.from_file(TOKENIZER)
    assert tokenizer.encode("a photo of a man") == [262, 266, 1304, 267, 262, 266, 847, 1]
    assert len(tokenizer.encode_padded("a photo of a man")) == 64


# --------------------------------------------------------------------------- prompts
def test_with_article() -> None:
    assert with_article("white shirt") == "a white shirt"
    assert with_article("orange polo shirt") == "an orange polo shirt"
    assert with_article("the house blazer") == "the house blazer"


def test_uniform_policy_prompts_and_description() -> None:
    policy = UniformPolicy(top="light blue shirt", bottoms=("navy trousers",))
    assert policy.outfit_prompts == ("a man wearing a light blue shirt and navy trousers",)
    assert policy.top_prompts == ("a light blue shirt", "a plain light blue shirt")
    assert policy.description == "light blue shirt with navy trousers"
    assert UniformPolicy().description == "white shirt with black or grey trousers"
    assert UniformPolicy(bottoms=("jeans", "black trousers")).description == (
        "white shirt with jeans or black trousers"
    )
    assert UniformPolicy(bottoms=()).description == "white shirt"


def test_shipped_prompt_bank_covers_the_default_configuration() -> None:
    bank = PromptBank.load(PROMPT_BANK_PATH)
    vectors = bank.embed(default_prompts())  # raises if any prompt is missing
    assert vectors.shape == (len(default_prompts()), 768)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3)


class FakeTextEncoder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def encode(self, texts):
        self.calls.append(list(texts))
        return np.eye(4, dtype=np.float32)[: len(self.calls[-1])]


def test_prompt_bank_uses_the_encoder_only_for_missing_prompts(tmp_path: Path) -> None:
    encoder = FakeTextEncoder()
    bank = PromptBank({"a photo of a man": np.ones(4, np.float32)}, encoder)  # type: ignore[arg-type]
    vectors = bank.embed(["A photo of a man.", "navy trousers", "navy trousers"])
    assert encoder.calls == [["navy trousers"]]
    assert vectors.shape == (3, 4)
    bank.save(tmp_path / "bank.npz")
    reloaded = PromptBank.load(tmp_path / "bank.npz")
    assert np.array_equal(reloaded.embed(["navy trousers"]), vectors[1:2])
    assert not reloaded.can_encode


def test_prompt_bank_without_encoder_explains_how_to_get_one() -> None:
    with pytest.raises(RecognitionError, match=r"download_models\.py text"):
        PromptBank({}).embed(["a maroon blazer"])


# --------------------------------------------------------------------------- crops
def test_image_blob_pads_to_a_neutral_square() -> None:
    blob = image_blob([np.full((200, 100, 3), 255, np.uint8)])
    assert blob.shape == (1, 3, 224, 224)
    assert blob[0, :, 112, 112] == pytest.approx([1.0, 1.0, 1.0])  # white person
    assert blob[0, :, 112, 2] == pytest.approx([0.0039, 0.0039, 0.0039], abs=0.01)  # grey pad


def test_person_crops_cuts_body_parts() -> None:
    frame = np.zeros((1080, 1920, 3), np.uint8)
    crops = person_crops(frame, (900, 100, 1000, 500))
    assert crops is not None and crops.upper is not None and crops.lower is not None
    assert crops.whole.shape[0] == pytest.approx(416, abs=2)  # 400 px + 2 % margins
    assert person_crops(frame, (900, 100, 1000, 150)) is None  # too small
    small = person_crops(frame, (900, 100, 960, 220))  # big enough for gender only
    assert small is not None and small.upper is None and small.lower is None
    assert crops.complete and small.complete
    # A person cut off by any edge of the frame is recognised, but never judged for
    # uniform: the hidden part may be exactly what decides it.
    for box in [
        (800, 800, 1100, 1080),  # legs below the frame
        (0, 100, 200, 600),  # cut at the left
        (1800, 100, 1920, 600),  # cut at the right
        (900, 0, 1000, 400),  # head above the frame
    ]:
        cut = person_crops(frame, box)
        assert cut is not None and not cut.complete
        assert cut.upper is None and cut.lower is None
    whole_only = person_crops(frame, (900, 100, 1000, 500), with_parts=False)
    assert whole_only is not None and whole_only.upper is None


# --------------------------------------------------------------------------- recogniser
def _unit(index: int, size: int = 8) -> np.ndarray:
    vector = np.zeros(size, np.float32)
    vector[index] = 1.0
    return vector


def _bank(man_like: np.ndarray) -> PromptBank:
    """Prompts whose embeddings make ``man_like`` crops a man in uniform."""
    policy = UniformPolicy()
    embeddings = {GENDER_PROMPTS[0]: man_like, GENDER_PROMPTS[1]: _unit(1)}
    for text in (*policy.outfit_prompts, *policy.top_prompts, *policy.bottoms):
        embeddings[text] = man_like
    for text in (
        *policy.outfit_alternative_prompts,
        *policy.top_alternatives,
        *policy.bottom_alternatives,
    ):
        embeddings[text] = _unit(2)
    return PromptBank({canonical_prompt(k): v for k, v in embeddings.items()})


def test_recogniser_scores_gender_and_uniform() -> None:
    engine = FakeEngine(_unit(0)[None])
    recognizer = AttributeRecognizer(engine, _bank(_unit(0)))
    crop = np.zeros((300, 100, 3), np.uint8)
    full = recognizer.observe(PersonCrops(crop, crop[:100], crop[150:]))
    assert full.male_margin == pytest.approx(1.0)
    assert full.uniform_margin == pytest.approx(1.0)
    assert full.views == 3 and engine.calls == 3
    whole = recognizer.observe(PersonCrops(crop))
    assert whole.views == 1
    assert recognizer.crop_ms > 0
    assert recognizer.label == "SigLIP · fake · CPU"


def test_image_engine_needs_the_model_files(tmp_path: Path) -> None:
    with pytest.raises(RecognitionError, match=r"download_models\.py"):
        create_image_engine(tmp_path, device="cpu")


@requires_general_models
def test_real_recogniser_runs_on_the_cpu() -> None:
    recognizer = build_recognizer_or_none(
        Settings(_env_file=None, models_dir=MODELS_DIR, recognition_device="cpu")
    )
    assert recognizer is not None
    assert "onnxruntime" in recognizer.label
    rng = np.random.default_rng(1)
    crop = rng.integers(0, 255, (320, 120, 3), dtype=np.uint8)
    observation = recognizer.observe(PersonCrops(crop, crop[:120], crop[180:]))
    assert np.isfinite(observation.male_margin) and observation.views == 3


# --------------------------------------------------------------------------- evidence
def test_evidence_decides_gender_after_enough_agreeing_looks() -> None:
    book = EvidenceBook(gender_samples=3, gender_margin=0.01, gender_agreement=0.75)
    book.add(1, Observation(0.05), at=0.0)
    assert book.gender(1) is None  # one look is not enough
    assert book.leans_male(1)
    book.add(1, Observation(0.03), at=0.1)
    assert book.gender(1) is None  # nor are two
    book.add(1, Observation(0.04), at=0.2)
    assert book.gender(1) is Gender.MALE
    for at, margin in enumerate((-0.04, -0.03, -0.02, 0.005)):
        book.add(2, Observation(margin), at=at / 10)
    assert book.gender(2) is Gender.FEMALE  # three of four looks agree
    for at, margin in enumerate((0.004, -0.002, 0.003)):
        book.add(3, Observation(margin), at=at / 10)
    assert book.gender(3) is None  # too close to call
    # An ambiguous person whose looks keep flipping stays undecided, even when the
    # average happens to clear the margin: no event is raised on a guess.
    for at, margin in enumerate((0.03, -0.02, 0.03, -0.01)):
        book.add(4, Observation(margin), at=at / 10)
    assert book.gender(4) is None
    assert book.gender(99) is None


def test_evidence_uniform_needs_views_of_the_clothing() -> None:
    book = EvidenceBook(uniform_threshold=0.02)
    for at in (0.0, 0.1):
        book.add(1, Observation(0.05, 0.04, views=1), at)  # whole body only
    assert book.uniform_ok(1) is None
    for at in (0.2, 0.3):
        book.add(1, Observation(0.05, 0.04, views=3), at)
    assert book.uniform_ok(1) is True
    for at in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        book.add(1, Observation(0.05, -0.03, views=3), at)  # took a jacket on
    assert book.uniform_ok(1) is False
    book.add(2, Observation(-0.05, -0.05, views=3), 0.0)
    book.add(2, Observation(-0.05, -0.05, views=3), 0.1)
    assert book.uniform_ok(2) is None  # never judged for women


def test_evidence_priority_and_forgetting() -> None:
    book = EvidenceBook(refresh_seconds=2.0)
    assert book.priority(1, now=0.0) == 3.0  # never seen
    book.add(1, Observation(0.05), at=0.0)
    assert book.priority(1, now=0.1) == 2.0  # undecided
    book.add(1, Observation(0.05, 0.05, 3), at=0.1)
    book.add(1, Observation(0.05, 0.05, 3), at=0.2)
    assert book.decided(1)
    assert book.priority(1, now=1.0) is None  # decided and checked recently
    assert 1.0 <= book.priority(1, now=3.0) < 2.0  # time for a re-check
    book.forget(keep=[2])
    assert book.tracks == {}


# --------------------------------------------------------------------------- worker
class SlowRecognizer:
    policy = UniformPolicy()
    label = "slow"
    crop_ms = 1.0

    def __init__(self) -> None:
        self.seen: list[int] = []

    def observe(self, crops: PersonCrops) -> Observation:
        time.sleep(0.02)
        self.seen.append(crops.whole.shape[0])
        if crops.whole.shape[0] == 13:
            raise ValueError("bad crop")
        return Observation(0.05)


def test_worker_runs_jobs_in_the_background() -> None:
    recognizer = SlowRecognizer()
    worker = RecognitionWorker(recognizer, max_pending=2)  # type: ignore[arg-type]
    crop = PersonCrops(np.zeros((100, 40, 3), np.uint8))
    worker.start()
    try:
        assert worker.submit(RecognitionJob(1, crop, 0.5))
        assert not worker.submit(RecognitionJob(1, crop, 0.6))  # already pending
        assert worker.pending(1)
        assert worker.submit(RecognitionJob(2, PersonCrops(np.zeros((13, 4, 3), np.uint8)), 0.6))
        deadline = time.monotonic() + 3
        results = []
        while len(recognizer.seen) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        time.sleep(0.05)
        results = worker.drain()
    finally:
        worker.stop()
    assert [(track, at) for track, _, at in results] == [(1, 0.5)]  # job 2 failed (logged)
    assert not worker.pending(1) and not worker.pending(2)
    assert not worker.running


def test_worker_refuses_jobs_when_full() -> None:
    worker = RecognitionWorker(SlowRecognizer(), max_pending=1)  # type: ignore[arg-type]
    crop = PersonCrops(np.zeros((100, 40, 3), np.uint8))
    assert worker.submit(RecognitionJob(1, crop, 0.0))  # not started: stays queued
    assert not worker.submit(RecognitionJob(2, crop, 0.0))
    worker.stop()  # never started: nothing to stop


# --------------------------------------------------------------------------- pipeline
class PeopleDetector:
    """The general detector's interface: people only, no taxonomy."""

    loaded = True
    taxonomy = None
    engine_label = "fake · CPU"
    title = "YOLOX-test"

    def __init__(self, boxes):
        self.boxes = boxes

    def detect(self, frame):
        return [(*box, 0.9, 0) for box in self.boxes]


class ColourRecognizer:
    """Bright crops are men in uniform, mid-grey crops men without, dark crops women."""

    policy = UniformPolicy()
    label = "colour · CPU"
    crop_ms = 2.0

    def observe(self, crops: PersonCrops) -> Observation:
        level = float(crops.whole.mean())
        male = 0.05 if level > 60 else -0.05
        uniform = 0.05 if level > 200 else -0.05
        views = 1 + (crops.upper is not None) + (crops.lower is not None)
        return Observation(male, uniform, views)


def _scene() -> np.ndarray:
    frame = np.zeros((480, 640, 3), np.uint8)
    frame[100:400, 100:200] = 128  # man, not in uniform
    frame[100:400, 220:320] = 30  # woman, next to him
    frame[100:400, 520:620] = 250  # man in uniform, 1.7 m from the woman
    return frame


def _general_pipeline(tmp_path: Path, **kwargs) -> VideoPipeline:
    return VideoPipeline(
        camera_id="cam",
        source="unused.avi",
        detector=PeopleDetector([(100, 100, 200, 400), (220, 100, 320, 400), (520, 100, 620, 400)]),
        session_factory=None,
        snapshot_dir=tmp_path,
        mirror=False,
        recognizer=ColourRecognizer(),  # type: ignore[arg-type]
        recognitions_per_frame=3,
        mixing_distance_m=1.5,
        **kwargs,
    )


def test_general_pipeline_recognises_people_and_applies_both_policies(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    events = []
    for i in range(16):
        events += pipeline.process_frame(_scene(), now=i * 0.1)[1]
    kinds = sorted(e.type.value for e in events)
    assert kinds == ["proximity", "uniform"]
    uniform = next(e for e in events if e.type.value == "uniform")
    assert uniform.details.startswith("Man (track 1) not in uniform")
    mixing = next(e for e in events if e.type.value == "proximity")
    assert mixing.details.startswith("Man (track 1) and woman (track 2) within")
    assert pipeline._describe(3) == ("Man · uniform", (60, 170, 40), True)
    assert pipeline._describe(2)[0] == "Woman"
    assert pipeline.status.people == 3
    assert pipeline.status.recognizer == "colour · CPU"
    assert pipeline.status.recognition_ms == 2.0
    assert pipeline.model_summary() == "YOLOX-test · fake · CPU"
    assert pipeline.recognition_mode == "recogniser"


def test_general_pipeline_recognises_in_the_background_when_started(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    assert pipeline.worker is not None
    pipeline.worker.start()
    try:
        deadline = time.monotonic() + 5
        now = 0.0
        while pipeline.evidence.uniform_ok(3) is None and time.monotonic() < deadline:
            pipeline.process_frame(_scene(), now=now)
            now += 0.1
            time.sleep(0.01)
    finally:
        pipeline.worker.stop()
    assert pipeline.evidence.uniform_ok(3) is True
    assert pipeline.evidence.gender(2) is Gender.FEMALE


def test_fit_frame_keeps_the_aspect_ratio() -> None:
    assert fit_frame(np.zeros((2160, 3840, 3), np.uint8), (640, 480)).shape == (360, 640, 3)
    same = np.zeros((480, 640, 3), np.uint8)
    assert fit_frame(same, (640, 480)) is same


# --------------------------------------------------------------------------- factory
def test_factory_lists_required_files(tmp_path: Path) -> None:
    general = Settings(_env_file=None, models_dir=tmp_path)
    assert [g[0].name for g in required_model_files(general)] == [
        "yolox_tiny.onnx",
        "vision_model_fp16.onnx",
    ]
    assert [p.name for p in missing_model_files(general)] == [
        "yolox_tiny.onnx",
        "vision_model_fp16.onnx",
    ]
    (tmp_path / "siglip-base-patch16-224").mkdir()
    (tmp_path / catalog.SIGLIP_VISION_INT8).write_bytes(b"x")  # either encoder will do
    assert [p.name for p in missing_model_files(general)] == ["yolox_tiny.onnx"]
    no_recognition = general.model_copy(update={"recognition_enabled": False})
    assert len(required_model_files(no_recognition)) == 1
    custom = general.model_copy(update={"detector": "custom", "model_path": tmp_path / "m.onnx"})
    assert required_model_files(custom) == [[tmp_path / "m.onnx"]]


def test_factory_recogniser_is_off_when_disabled_or_missing(tmp_path: Path, caplog) -> None:
    settings = Settings(_env_file=None, models_dir=tmp_path)
    assert (
        build_recognizer_or_none(settings.model_copy(update={"recognition_enabled": False})) is None
    )
    assert build_recognizer_or_none(settings) is None
    assert "Person recognition is off" in caplog.text
    policy = uniform_policy(settings.model_copy(update={"uniform_top": "blue shirt"}))
    assert policy.top == "blue shirt" and policy.bottoms[0] == "black trousers"


# --------------------------------------------------------------------------- scenarios
def _video(path: Path, frames: int = 20, fps: int = 10) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (640, 480))
    for _ in range(frames):
        writer.write(_scene())
    writer.release()
    return path


def test_manifest_parsing_and_validation(tmp_path: Path) -> None:
    manifest = tmp_path / "s.toml"
    manifest.write_text(
        '[clips."a/b.mp4"]\nmixing = true\nnote = "x"\n'
        '[clips."c.mp4"]\nuniform_violation = false\n',
        encoding="utf-8",
    )
    loaded = scenarios.load_manifest(manifest)
    assert loaded["a/b.mp4"] == scenarios.Expectation(True, None, "x")
    assert loaded["c.mp4"].uniform_violation is False
    manifest.write_text('[clips."a.mp4"]\nmixin = true\n', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown field"):
        scenarios.load_manifest(manifest)
    manifest.write_text('[clips."a.mp4"]\nmixing = "yes"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="true or false"):
        scenarios.load_manifest(manifest)


def test_run_clip_and_score(tmp_path: Path, monkeypatch) -> None:
    clips = tmp_path / "clips"
    clips.mkdir()
    _video(clips / "couple.avi")
    settings = Settings(_env_file=None, mixing_min_seconds=0.5, mixing_distance_m=1.5)
    result = scenarios.run_clip(
        clips / "couple.avi",
        settings,
        PeopleDetector([(100, 100, 200, 400), (220, 100, 320, 400), (520, 100, 620, 400)]),
        ColourRecognizer(),
        fps=10,
        snapshots=tmp_path / "snaps",
        key="couple.avi",
    )
    assert result.people == ["man (no uniform)", "woman", "man (uniform)"]
    assert result.mixing and result.uniform_violation
    assert len(list((tmp_path / "snaps").glob("*.jpg"))) == 2
    result.expected = scenarios.Expectation(mixing=True, uniform_violation=False)
    assert result.checks() == {"mixing": True, "uniform_violation": False}
    assert result.passed is False
    table = scenarios.format_table([result])
    assert "yes ok" in table and "yes WRONG" in table and "FAIL" in table
    assert scenarios.summary([result]) == {
        "clips": 1,
        "scored_clips": 1,
        "passed_clips": 0,
        "checks": 2,
        "passed_checks": 1,
    }
    scenarios.write_report(tmp_path / "r.json", [result], settings, {"recognizer": "colour"})
    assert '"passed_checks": 1' in (tmp_path / "r.json").read_text(encoding="utf-8")


def test_scenario_cli_template_and_missing_models(tmp_path: Path, monkeypatch, capsys) -> None:
    clips = tmp_path / "clips"
    (clips / "gate").mkdir(parents=True)
    _video(clips / "gate" / "one.avi", frames=2)
    template = tmp_path / "s.toml"
    assert cv_main(["scenarios", str(clips), "--init", str(template)]) == 0
    assert '[clips."gate/one.avi"]' in template.read_text(encoding="utf-8")
    assert scenarios.load_manifest(template)["gate/one.avi"].mixing is None

    monkeypatch.setenv("UNISHIELD_MODELS_DIR", str(tmp_path / "empty"))
    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        assert cv_main(["scenarios", str(clips)]) == 2
        assert "missing model files" in capsys.readouterr().err
        assert cv_main(["scenarios", str(tmp_path / "nope")]) == 2
    finally:
        get_settings.cache_clear()


# --------------------------------------------------------------------------- catalogue
def _download_script():
    spec = importlib.util.spec_from_file_location(
        "download_models", REPO_ROOT / "scripts" / "download_models.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


def test_backend_catalogue_matches_the_download_script() -> None:
    script = _download_script()
    downloadable = {item.path for item in script.CATALOGUE if not item.bundle.startswith("custom")}
    assert set(catalog.MODEL_FILES) == downloadable
    assert all(len(item.sha256) == 64 for item in script.CATALOGUE)
    general = {item.path for item in script.select(["general"])}
    assert catalog.PERSON_MODELS["yolox-tiny"].path in general
    assert catalog.SIGLIP_VISION_INT8 in general and catalog.SIGLIP_TEXT not in general
    assert catalog.SIGLIP_VISION_FP16 not in general  # GPU bundle: not in CPU images
    assert script.DEFAULT_BUNDLES == ("general", "gpu", "text")
    with pytest.raises(SystemExit):
        script.select(["nonsense"])


def test_download_script_verifies_checksums(tmp_path: Path) -> None:
    script = _download_script()
    source = tmp_path / "source.bin"
    source.write_bytes(b"model bytes")
    digest = hashlib.sha256(b"model bytes").hexdigest()
    good = script.ModelFile("x/m.bin", source.as_uri(), digest, 0.1, "general", "test")
    assert script.fetch(good, tmp_path / "models")
    assert (tmp_path / "models" / "x" / "m.bin").read_bytes() == b"model bytes"
    assert script.fetch(good, tmp_path / "models")  # already present and verified
    bad = script.ModelFile("x/n.bin", source.as_uri(), "0" * 64, 0.1, "general", "test")
    assert not script.fetch(bad, tmp_path / "models")
    assert not (tmp_path / "models" / "x" / "n.bin").exists()
    assert script.main(["--list"]) == 0
