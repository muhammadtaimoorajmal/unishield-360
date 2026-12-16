"""The site's detection policy: wording, strictness, live changes and the uniform preview."""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.policy import _shipped_bank
from app.core.config import Settings
from app.cv import catalog
from app.cv.evidence import EvidenceBook
from app.cv.manager import CameraConfig, CameraManager
from app.cv.pipeline import Preview, PreviewPerson
from app.cv.policy import (
    STRICTNESS_THRESHOLDS,
    PolicyConfig,
    Strictness,
    clean_wording,
    describe_changes,
    missing_prompts,
    strictness_of,
    wording_problem,
)
from app.cv.recognition import (
    AttributeRecognizer,
    Observation,
    PersonCrops,
    PromptBank,
    RecognitionError,
    UniformPolicy,
)
from app.models import AuditEvent, Camera, Role, SitePolicy
from app.models.audit import AuditAction
from tests.test_cameras import FakePipeline, config
from tests.test_perception import ColourRecognizer, FakeEngine, _bank, _general_pipeline, _scene
from tests.test_perception import _unit as unit

DEFAULT = PolicyConfig()


# --------------------------------------------------------------------------- policy rules
def test_strictness_names_and_thresholds() -> None:
    assert STRICTNESS_THRESHOLDS[Strictness.BALANCED] == UniformPolicy().threshold
    for name, value in STRICTNESS_THRESHOLDS.items():
        assert strictness_of(value) is name
    assert strictness_of(0.02) is Strictness.CUSTOM
    relaxed, strict = (STRICTNESS_THRESHOLDS[s] for s in (Strictness.RELAXED, Strictness.STRICT))
    assert relaxed < STRICTNESS_THRESHOLDS[Strictness.BALANCED] < strict


def test_wording_is_cleaned() -> None:
    assert clean_wording("  White   Shirt ") == "white shirt"


def test_policy_from_settings_and_rows(settings: Settings) -> None:
    custom = settings.model_copy(
        update={
            "uniform_top": " Sky Blue  Shirt",
            "uniform_bottoms": ["Navy trousers", " "],
            "uniform_threshold": 0.03,
            "mixing_enabled": False,
            "mixing_min_seconds": 2.5,
        }
    )
    policy = PolicyConfig.from_settings(custom)
    assert policy.uniform_top == "sky blue shirt"
    assert policy.uniform_bottoms == ("navy trousers",)
    assert policy.strictness is Strictness.STRICT
    assert (policy.mixing_enabled, policy.mixing_min_seconds) == (False, 2.5)
    assert policy.uniform_policy == UniformPolicy(
        top="sky blue shirt", bottoms=("navy trousers",), threshold=0.03
    )
    row = SitePolicy(
        uniform_enabled=True,
        uniform_top="white shirt",
        uniform_bottoms=[],
        uniform_threshold=0.01,
        mixing_enabled=True,
        mixing_min_seconds=1.0,
        clips_enabled=True,
        merge_minutes=5,
        retention_days=90,
        dismissed_retention_days=7,
    )
    assert PolicyConfig.of(row) == DEFAULT  # an empty list falls back to the default


def test_same_wording_and_changes() -> None:
    stricter = replace(DEFAULT, uniform_threshold=0.03, mixing_enabled=False)
    assert stricter.same_wording(DEFAULT)
    assert not replace(DEFAULT, uniform_top="blue shirt").same_wording(DEFAULT)
    assert describe_changes(DEFAULT, stricter) == {
        "uniform_threshold": [0.01, 0.03],
        "mixing_enabled": [True, False],
    }
    reworded = replace(DEFAULT, uniform_bottoms=("black trousers",))
    assert describe_changes(DEFAULT, reworded) == {
        "uniform_bottoms": [list(DEFAULT.uniform_bottoms), ["black trousers"]]
    }


def test_built_in_wording_needs_no_text_encoder() -> None:
    bank = _shipped_bank()
    assert missing_prompts(DEFAULT.uniform_policy, bank) == []
    # Fewer trousers than the default: every prompt is still in the shipped bank.
    fewer = UniformPolicy(bottoms=("black trousers",))
    assert wording_problem(fewer, bank, can_encode=False) is None
    new = UniformPolicy(top="maroon blazer")
    assert missing_prompts(new, bank)
    problem = wording_problem(new, bank, can_encode=False)
    assert problem is not None and "download_models.py text" in problem
    assert wording_problem(new, bank, can_encode=True) is None


# --------------------------------------------------------------------------- recogniser
class CountingEncoder:
    """Text encoder: every prompt it is asked for points the same way (unit 0)."""

    def __init__(self) -> None:
        self.calls = 0

    def encode(self, texts: list[str]) -> np.ndarray:
        self.calls += 1
        return np.stack([unit(0) for _ in texts])


def test_recogniser_takes_a_new_uniform_wording() -> None:
    bank = _bank(unit(0))
    recognizer = AttributeRecognizer(FakeEngine(unit(0)[None]), bank)
    crop = np.zeros((300, 100, 3), np.uint8)
    crops = PersonCrops(crop, crop[:100], crop[150:])
    assert recognizer.observe(crops).uniform_margin == pytest.approx(1.0)

    blazer = UniformPolicy(top="maroon blazer")
    with pytest.raises(RecognitionError, match="text encoder"):
        recognizer.set_policy(blazer)
    assert recognizer.policy == UniformPolicy()  # unchanged after the failure
    assert recognizer.observe(crops).uniform_margin == pytest.approx(1.0)

    bank._encoder = CountingEncoder()  # type: ignore[assignment]
    recognizer.set_policy(blazer)
    assert recognizer.policy is blazer
    # The new outfit prompts (unit 0) tie with... nothing: alternatives are unit 2.
    assert recognizer.observe(crops).uniform_margin == pytest.approx(1.0)


def test_recogniser_previews_another_wording_without_switching() -> None:
    bank = _bank(unit(0))
    recognizer = AttributeRecognizer(FakeEngine(unit(0)[None]), bank)
    crop = np.zeros((300, 100, 3), np.uint8)
    crops = PersonCrops(crop, crop[:100], crop[150:])
    # A red shirt looks nothing like the crop; black trousers still do.
    bank._embeddings.update(
        {
            "a man wearing a red shirt and black trousers": unit(3),
            "a red shirt": unit(3),
            "a plain red shirt": unit(3),
        }
    )
    red = UniformPolicy(top="red shirt", bottoms=("black trousers",))
    prompts = recognizer.prompts_for(red)
    # Only the trousers still match (1 of 3 views): the shirt no longer does.
    assert recognizer.observe(crops, prompts).uniform_margin == pytest.approx(1 / 3)
    assert recognizer.observe(crops).uniform_margin == pytest.approx(1.0)
    assert recognizer.policy == UniformPolicy()


def test_text_encoder_loads_only_when_a_new_wording_needs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[tuple[Path, Path]] = []

    class LazyEncoder(CountingEncoder):
        def __init__(self, model: Path, tokenizer: Path) -> None:
            super().__init__()
            built.append((model, tokenizer))

    monkeypatch.setattr("app.cv.recognition.TextEncoder", LazyEncoder)
    for name in (catalog.SIGLIP_TEXT, catalog.SIGLIP_TOKENIZER):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"")
    bank = PromptBank.load(models_dir=tmp_path)
    assert bank.can_encode and built == []  # nothing loaded at start
    bank.embed(UniformPolicy().all_prompts())  # the built-in wording: still nothing
    assert built == []
    bank.embed(["a maroon blazer", "a man wearing a maroon blazer"])
    bank.embed(["a navy blazer"])
    assert len(built) == 1  # loaded once, on first need
    assert not PromptBank.load(models_dir=tmp_path / "none").can_encode


def test_prompt_bank_knows_what_it_has() -> None:
    bank = PromptBank({"a photo of a man": unit(0)})
    assert bank.has("A photo of a man.")
    assert not bank.has("a photo of a woman")


# --------------------------------------------------------------------------- evidence
def test_reset_uniform_keeps_gender() -> None:
    book = EvidenceBook()
    for i in range(3):
        book.add(1, Observation(0.05, -0.05, 3), at=i)
    assert book.uniform_ok(1) is False
    book.reset_uniform()
    assert book.uniform_ok(1) is None
    assert book.gender(1) is not None


# --------------------------------------------------------------------------- pipeline
def test_pipeline_takes_policy_changes_live(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    pipeline.configure(
        mixing_min_seconds=3.0,
        uniform_threshold=0.03,
        uniform_description="blue shirt with black trousers",
    )
    assert pipeline.mixing.min_seconds == 3.0
    assert pipeline.evidence.uniform_threshold == 0.03
    assert pipeline.uniform_description == "blue shirt with black trousers"
    events = []
    for i in range(16):
        events += pipeline.process_frame(_scene(), now=i * 0.1)[1]
    uniform = next(e for e in events if e.type.value == "uniform")
    assert uniform.details.endswith("(blue shirt with black trousers)")


def test_rewording_forgets_uniform_looks_but_not_gender(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    for i in range(8):
        pipeline.process_frame(_scene(), now=i * 0.1)
    assert pipeline.evidence.uniform_ok(3) is True
    pipeline.configure(reset_uniform=True)
    assert pipeline.evidence.uniform_ok(3) is True  # applied on the next frame, not here
    pipeline.process_frame(_scene(), now=1.0)
    assert pipeline._uniform_since == 1.0
    evidence = pipeline.evidence.tracks[3]
    assert len(evidence.uniform) <= 1 and len(evidence.male) > 1


class StaleWorker:
    """A recognition worker holding a look taken before the uniform was reworded."""

    running = True

    def __init__(self, at: float) -> None:
        self.at = at

    def drain(self) -> list[tuple[int, Observation, float]]:
        results, self.at = ([(3, Observation(0.05, 0.05, 3), self.at)] if self.at else []), 0.0
        return results

    def pending(self, track_id: int) -> bool:
        return True  # nothing new is submitted

    def submit(self, job: Any) -> bool:
        return True


def test_looks_taken_before_a_rewording_count_for_gender_only(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    pipeline.configure(reset_uniform=True)
    pipeline.process_frame(_scene(), now=5.0)
    pipeline.worker = StaleWorker(at=4.9)  # type: ignore[assignment]
    evidence = pipeline.evidence.tracks[3]
    male, uniform = len(evidence.male), len(evidence.uniform)
    pipeline.process_frame(_scene(), now=5.1)
    assert len(evidence.male) == male + 1  # the stale look still counts for gender
    assert len(evidence.uniform) == uniform  # but not for the uniform


def test_overlays_never_touch_the_camera_frame(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)  # 640x480 and not mirrored: no resize, no flip
    frame = _scene()
    untouched = frame.copy()
    for i in range(8):
        annotated, _ = pipeline.process_frame(frame, now=i * 0.1)
    assert np.array_equal(frame, untouched)
    assert not np.array_equal(annotated, untouched)


def test_preview_judges_the_newest_frame(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    recognizer = ColourRecognizer()
    assert pipeline.preview(recognizer.observe, 0.01) is None  # nothing analysed yet
    pipeline.process_frame(_scene(), now=0.0)
    preview = pipeline.preview(recognizer.observe, 0.01)
    assert preview is not None
    assert (preview.width, preview.height) == (640, 480)
    people = {p.track: p for p in preview.people}
    assert people[1].gender == "man" and people[1].uniform == "no_uniform"
    assert people[2].gender == "woman" and people[2].uniform is None
    assert people[3].gender == "man" and people[3].uniform == "uniform"
    assert people[1].box == pytest.approx((100 / 640, 100 / 480, 200 / 640, 400 / 480), abs=1e-4)
    assert people[3].margin == pytest.approx(0.05)
    # A threshold above everyone's margin: nobody is in uniform.
    strict = pipeline.preview(recognizer.observe, 0.1)
    assert strict is not None and {p.uniform for p in strict.people} == {"no_uniform", None}
    # The picture is the clean camera frame, without labels.
    picture = cv2.imdecode(np.frombuffer(preview.jpeg, np.uint8), cv2.IMREAD_COLOR)
    assert float(picture[70:98, 100:200].mean()) < 8  # where a label would be drawn


def test_preview_leaves_far_or_cut_off_men_unjudged(tmp_path: Path) -> None:
    pipeline = _general_pipeline(tmp_path)
    pipeline.process_frame(_scene(), now=0.0)

    def whole_body_only(crops: PersonCrops) -> Observation:
        return Observation(0.05, 0.05, views=1)

    preview = pipeline.preview(whole_body_only, 0.01)
    assert preview is not None
    assert {p.uniform for p in preview.people} == {"not_judged"}

    def unsure(crops: PersonCrops) -> Observation:
        return Observation(0.0, None, views=0)

    preview = pipeline.preview(unsure, 0.01)
    assert preview is not None
    assert {(p.gender, p.uniform) for p in preview.people} == {("unsure", None)}


# --------------------------------------------------------------------------- manager
class FakeRecognizer:
    """The shared recogniser's interface, remembering what it was asked."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.policies: list[UniformPolicy] = []
        self.encoded: list[UniformPolicy] = []
        self.looks: list[Any] = []

    def prompts_for(self, policy: UniformPolicy) -> str:
        if self.fail:
            raise RecognitionError("no text embedding for: a man wearing a maroon blazer")
        self.encoded.append(policy)
        return f"prompts:{policy.top}"

    def set_policy(self, policy: UniformPolicy) -> None:
        self.prompts_for(policy)
        self.policies.append(policy)

    def observe(self, crops: Any, prompts: Any = None) -> Observation:
        self.looks.append(prompts)
        return Observation(0.05, 0.05, 3)


class PreviewPipeline(FakePipeline):
    recognizer: Any = "shared"

    def __init__(self, config: CameraConfig) -> None:
        super().__init__(config)
        self.previews: list[float] = []
        self.picture = True

    def preview(self, observe: Callable[[Any], Observation], threshold: float) -> Preview | None:
        if not self.picture:
            return None
        observe("crops")
        self.previews.append(threshold)
        person = PreviewPerson(1, (0.1, 0.2, 0.3, 0.9), "man", "uniform", 0.05)
        return Preview(b"\xff\xd8JPEG", 640, 480, (person,))


def policy_manager(
    settings: Settings, recognizer: Any = None
) -> tuple[CameraManager, list[PreviewPipeline]]:
    built: list[PreviewPipeline] = []

    def factory(config: CameraConfig, detector: Any, shared: Any) -> PreviewPipeline:
        pipeline = PreviewPipeline(config)
        built.append(pipeline)
        return pipeline

    manager = CameraManager(
        settings,
        None,
        enabled=True,
        pipeline_factory=factory,
        models_factory=lambda: ("detector", recognizer),
    )
    return manager, built


def test_manager_applies_a_new_policy_to_every_camera(settings: Settings) -> None:
    recognizer = FakeRecognizer()
    manager, built = policy_manager(settings, recognizer)
    manager.apply(config(1, "gate"))
    manager.apply(config(2, "library", uniform_enabled=False))
    stricter = replace(manager.policy, uniform_threshold=0.03, mixing_min_seconds=2.0)
    manager.set_policy(stricter)
    for pipeline in built:
        last = pipeline.configured[-1]
        assert last["uniform_threshold"] == 0.03 and last["mixing_min_seconds"] == 2.0
        assert last["reset_uniform"] is False
    assert built[1].configured[-1]["uniform_enabled"] is False  # the camera's own switch
    assert not any(p.stopped for p in built)

    blazer = replace(stricter, uniform_top="maroon blazer")
    manager.prepare_policy(blazer)
    assert recognizer.encoded[-1].top == "maroon blazer"
    manager.set_policy(blazer)
    assert recognizer.policies[-1].top == "maroon blazer"
    assert all(p.configured[-1]["reset_uniform"] is True for p in built)
    assert built[0].configured[-1]["uniform_description"].startswith("maroon blazer with")

    off = replace(blazer, uniform_enabled=False, mixing_enabled=False)
    manager.set_policy(off)
    assert (
        built[0].configured[-1]["uniform_enabled"],
        built[0].configured[-1]["mixing_enabled"],
    ) == (
        False,
        False,
    )
    # A camera started later takes the current policy.
    manager.apply(config(3, "canteen"))
    assert built[2].configured[0]["mixing_enabled"] is False


def test_manager_prepares_only_new_wording(settings: Settings) -> None:
    recognizer = FakeRecognizer(fail=True)
    manager, _ = policy_manager(settings, recognizer)
    manager.prepare_policy(replace(manager.policy, uniform_top="maroon blazer"))  # not loaded
    manager.apply(config())
    manager.prepare_policy(replace(manager.policy, uniform_threshold=0.03))  # same words
    with pytest.raises(RecognitionError):
        manager.prepare_policy(replace(manager.policy, uniform_top="maroon blazer"))


def test_manager_preview(settings: Settings) -> None:
    recognizer = FakeRecognizer()
    manager, built = policy_manager(settings, recognizer)
    with pytest.raises(LookupError):
        manager.preview(1, manager.policy)
    manager.apply(config())
    draft = replace(manager.policy, uniform_top="blue shirt", uniform_threshold=0.03)
    preview = manager.preview(1, draft)
    assert preview.people[0].uniform == "uniform"
    assert built[0].previews == [0.03]
    assert recognizer.looks == ["prompts:blue shirt"]  # judged by the draft, not the saved
    assert recognizer.policies == []  # nothing was switched
    built[0].picture = False
    with pytest.raises(LookupError, match="no picture"):
        manager.preview(1, draft)


def test_manager_preview_needs_a_recogniser(settings: Settings) -> None:
    manager, _ = policy_manager(settings, recognizer=None)
    manager.apply(config())
    with pytest.raises(RuntimeError, match="not available"):
        manager.preview(1, manager.policy)


# --------------------------------------------------------------------------- API
URL = "/api/v1/policy"


@pytest.fixture
def no_encoder(app: FastAPI, anon: TestClient, settings: Settings, tmp_path: Path) -> Settings:
    """The server without the optional text encoder (as CI and most installs)."""
    app.state.settings = settings.model_copy(update={"models_dir": tmp_path / "no-models"})
    return app.state.settings


@pytest.fixture
def with_encoder(app: FastAPI, anon: TestClient, settings: Settings, tmp_path: Path) -> Settings:
    models = tmp_path / "models"
    for name in (catalog.SIGLIP_TEXT, catalog.SIGLIP_TOKENIZER):
        (models / name).parent.mkdir(parents=True, exist_ok=True)
        (models / name).write_bytes(b"")
    app.state.settings = settings.model_copy(update={"models_dir": models})
    return app.state.settings


@pytest.fixture
def cameras(app: FastAPI, anon: TestClient, settings: Settings) -> Iterator[Any]:
    """A camera manager with fake pipelines and a fake recogniser."""
    recognizer = FakeRecognizer()
    manager, built = policy_manager(settings, recognizer)
    app.state.cameras = manager
    yield manager, built, recognizer
    manager.stop_all()


def _audit(db: Session) -> list[AuditEvent]:
    db.expire_all()
    return list(
        db.scalars(select(AuditEvent).where(AuditEvent.action == AuditAction.POLICY_UPDATED))
    )


def test_policy_is_created_from_the_settings(client: TestClient, no_encoder: Settings) -> None:
    body = client.get(URL).json()
    assert body["uniform_enabled"] is True
    assert body["uniform_top"] == "white shirt"
    assert body["uniform_bottoms"] == ["black trousers", "grey trousers", "dark grey trousers"]
    assert body["uniform_strictness"] == "balanced"
    assert body["uniform_threshold"] == pytest.approx(0.01)
    assert body["uniform_description"] == "white shirt with black or grey trousers"
    assert (body["mixing_enabled"], body["mixing_min_seconds"]) == (True, 1.0)
    assert body["rewording_available"] is False
    assert body["default_top"] == "white shirt"
    assert body["updated_by_name"] is None


def test_startup_loads_the_saved_policy(app: FastAPI, anon: TestClient, db: Session) -> None:
    row = db.get(SitePolicy, 1)
    assert row is not None
    assert app.state.cameras.policy == PolicyConfig.of(row)


def test_admin_changes_switches_and_strictness(
    client: TestClient, cameras: Any, db: Session, no_encoder: Settings
) -> None:
    manager, built, _ = cameras
    manager.apply(config())
    response = client.patch(
        URL, json={"mixing_enabled": False, "uniform_strictness": "strict", "mixing_min_seconds": 2}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["uniform_strictness"] == "strict"
    assert body["uniform_threshold"] == pytest.approx(0.03)
    assert (body["mixing_enabled"], body["mixing_min_seconds"]) == (False, 2.0)
    assert body["updated_by_name"] and body["updated_at"]
    live = built[0].configured[-1]
    assert (live["mixing_enabled"], live["uniform_threshold"]) == (False, 0.03)
    assert manager.policy.mixing_min_seconds == 2.0
    [event] = _audit(db)
    assert event.details == {
        "changes": {
            "uniform_threshold": [0.01, 0.03],
            "mixing_enabled": [True, False],
            "mixing_min_seconds": [1.0, 2.0],
        }
    }
    # The same values again change nothing and log nothing.
    assert client.patch(URL, json={"mixing_enabled": False}).status_code == 200
    assert len(_audit(db)) == 1


def test_custom_threshold_reads_as_custom(client: TestClient, no_encoder: Settings) -> None:
    body = client.patch(URL, json={"uniform_threshold": 0.02}).json()
    assert (body["uniform_strictness"], body["uniform_threshold"]) == ("custom", 0.02)


def test_built_in_wording_works_without_the_text_encoder(
    client: TestClient, no_encoder: Settings, db: Session
) -> None:
    response = client.patch(URL, json={"uniform_bottoms": ["Black  Trousers", "grey trousers"]})
    assert response.status_code == 200, response.text
    assert response.json()["uniform_bottoms"] == ["black trousers", "grey trousers"]
    assert response.json()["uniform_description"] == "white shirt with black or grey trousers"


def test_new_wording_needs_the_text_encoder(
    client: TestClient, no_encoder: Settings, db: Session
) -> None:
    response = client.patch(URL, json={"uniform_top": "maroon blazer"})
    assert response.status_code == 422
    assert "text encoder" in response.json()["detail"]
    assert client.get(URL).json()["uniform_top"] == "white shirt"  # nothing saved
    assert _audit(db) == []


def test_new_wording_with_the_text_encoder(
    client: TestClient, with_encoder: Settings, cameras: Any, db: Session
) -> None:
    manager, built, recognizer = cameras
    manager.apply(config())
    assert client.get(URL).json()["rewording_available"] is True
    response = client.patch(
        URL, json={"uniform_top": "Sky blue shirt", "uniform_bottoms": ["navy trousers"]}
    )
    assert response.status_code == 200, response.text
    assert response.json()["uniform_description"] == "sky blue shirt with navy trousers"
    assert recognizer.policies[-1].top == "sky blue shirt"
    assert built[0].configured[-1]["reset_uniform"] is True


def test_wording_the_recogniser_cannot_encode_is_refused(
    client: TestClient, with_encoder: Settings, cameras: Any, db: Session
) -> None:
    manager, _, recognizer = cameras
    manager.apply(config())
    recognizer.fail = True
    response = client.patch(URL, json={"uniform_top": "maroon blazer"})
    assert response.status_code == 422
    assert client.get(URL).json()["uniform_top"] == "white shirt"


@pytest.mark.parametrize(
    "payload",
    [
        {"uniform_top": "x"},
        {"uniform_top": "w" * 81},
        {"uniform_top": "white shirt; drop table"},
        {"uniform_top": "قمیض"},
        {"uniform_bottoms": []},
        {"uniform_bottoms": ["black trousers"] * 2},
        {"uniform_bottoms": [f"colour {c} trousers" for c in "abcdefg"]},
        {"uniform_strictness": "extreme"},
        {"uniform_strictness": "strict", "uniform_threshold": 0.03},
        {"uniform_threshold": 0.5},
        {"mixing_min_seconds": 61},
        {"mixing_min_seconds": -1},
    ],
)
def test_invalid_policy_changes_are_rejected(
    client: TestClient, no_encoder: Settings, payload: dict
) -> None:
    assert client.patch(URL, json=payload).status_code == 422


def test_policy_roles(client_as: Callable[[Role], TestClient], anon: TestClient) -> None:
    assert anon.get(URL).status_code == 401
    assert client_as(Role.SECURITY).get(URL).status_code == 200
    for role in (Role.SECURITY, Role.FACULTY, Role.STUDENT):
        assert client_as(role).patch(URL, json={"mixing_enabled": False}).status_code == 403
        preview = client_as(role).post(f"{URL}/preview", json={"camera_id": 1})
        assert preview.status_code == 403
    for role in (Role.FACULTY, Role.STUDENT):
        assert client_as(role).get(URL).status_code == 403
    assert client_as(Role.OWNER).patch(URL, json={"mixing_enabled": False}).status_code == 200


def _camera(db: Session) -> Camera:
    camera = Camera(key="gate", name="Gate", source="0")
    db.add(camera)
    db.commit()
    return camera


def test_preview_on_a_camera(
    client: TestClient, cameras: Any, db: Session, no_encoder: Settings
) -> None:
    manager, built, _ = cameras
    camera = _camera(db)
    assert client.post(f"{URL}/preview", json={"camera_id": 999}).status_code == 404
    response = client.post(f"{URL}/preview", json={"camera_id": camera.id})
    assert response.status_code == 503  # not running

    manager.apply(CameraConfig.of(camera))
    response = client.post(
        f"{URL}/preview",
        json={
            "camera_id": camera.id,
            "uniform_bottoms": ["black trousers"],
            "uniform_strictness": "strict",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["image"].startswith("data:image/jpeg;base64,")
    assert base64.b64decode(body["image"].split(",", 1)[1]) == b"\xff\xd8JPEG"
    assert (body["width"], body["height"]) == (640, 480)
    assert body["uniform_description"] == "white shirt with black trousers"
    assert body["uniform_threshold"] == pytest.approx(0.03)
    assert body["people"] == [
        {
            "track": 1,
            "box": [0.1, 0.2, 0.3, 0.9],
            "gender": "man",
            "uniform": "uniform",
            "margin": 0.05,
        }
    ]
    assert built[0].previews == [0.03]
    assert client.get(URL).json()["uniform_strictness"] == "balanced"  # nothing saved

    refused = client.post(
        f"{URL}/preview", json={"camera_id": camera.id, "uniform_top": "maroon blazer"}
    )
    assert refused.status_code == 422


def test_preview_without_recognition(
    client: TestClient, app: FastAPI, settings: Settings, db: Session, no_encoder: Settings
) -> None:
    manager, _ = policy_manager(settings, recognizer=None)
    app.state.cameras = manager
    camera = _camera(db)
    manager.apply(CameraConfig.of(camera))
    try:
        response = client.post(f"{URL}/preview", json={"camera_id": camera.id})
    finally:
        manager.stop_all()
    assert response.status_code == 409
