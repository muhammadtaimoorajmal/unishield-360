"""Inference engines: choice, fallback and agreement with each other."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pytest

from app.cv import inference
from app.cv.detector import PersonDetector
from app.cv.inference import (
    EngineError,
    InferenceEngine,
    OnnxRuntimeEngine,
    OpenVinoEngine,
    create_engine,
    openvino_available,
)
from tests.conftest import MODEL_PATH, requires_model

ALL_ORT = {
    "CUDAExecutionProvider",
    "DmlExecutionProvider",
    "CoreMLExecutionProvider",
    "CPUExecutionProvider",
}


class FakeEngine(InferenceEngine):
    name = "fake"

    def __init__(self, output: np.ndarray | None = None, error: Exception | None = None) -> None:
        self.output = output
        self.error = error
        self.calls = 0

    def run(self, blob: np.ndarray) -> np.ndarray:
        self.calls += 1
        if self.error is not None:
            raise self.error
        assert blob.shape == (1, 3, 640, 640)
        assert blob.dtype == np.float32
        return self.output if self.output is not None else np.zeros((1, 11, 8400), np.float32)


# --------------------------------------------------------------------------- device choice
@pytest.mark.parametrize(
    ("device", "available", "expected"),
    [
        ("auto", {"CPUExecutionProvider"}, "CPUExecutionProvider"),
        ("auto", ALL_ORT, "CUDAExecutionProvider"),
        ("auto", {"DmlExecutionProvider", "CPUExecutionProvider"}, "DmlExecutionProvider"),
        ("gpu", {"DmlExecutionProvider", "CPUExecutionProvider"}, "DmlExecutionProvider"),
        ("cpu", ALL_ORT, "CPUExecutionProvider"),
        ("cuda", ALL_ORT, "CUDAExecutionProvider"),
        ("coreml", ALL_ORT, "CoreMLExecutionProvider"),
    ],
)
def test_onnxruntime_provider_choice(device: str, available: set[str], expected: str) -> None:
    assert OnnxRuntimeEngine._choose_provider(device, available) == expected


@pytest.mark.parametrize(
    ("device", "available", "message"),
    [
        ("gpu", {"CPUExecutionProvider"}, "no GPU provider"),
        ("cuda", {"CPUExecutionProvider"}, "not available"),
        ("npu", ALL_ORT, "does not support"),
        ("auto", set(), "no usable execution provider"),
    ],
)
def test_onnxruntime_provider_errors(device: str, available: set[str], message: str) -> None:
    with pytest.raises(EngineError, match=message):
        OnnxRuntimeEngine._choose_provider(device, available)


@pytest.mark.parametrize(
    ("device", "available", "expected"),
    [
        ("auto", ["CPU"], "CPU"),
        ("auto", ["CPU", "GPU"], "GPU"),
        ("auto", ["CPU", "GPU.0", "GPU.1"], "GPU.0"),
        ("auto", ["CPU", "NPU"], "NPU"),
        ("auto", ["CPU", "NPU", "GPU"], "GPU"),
        ("cpu", ["CPU", "GPU"], "CPU"),
        ("npu", ["CPU", "NPU"], "NPU"),
    ],
)
def test_openvino_device_choice(device: str, available: list[str], expected: str) -> None:
    assert OpenVinoEngine._choose_device(device, available) == expected


@pytest.mark.parametrize(("device", "available"), [("gpu", ["CPU"]), ("cuda", ["CPU", "GPU"])])
def test_openvino_device_errors(device: str, available: list[str]) -> None:
    with pytest.raises(EngineError):
        OpenVinoEngine._choose_device(device, available)


# --------------------------------------------------------------------------- factory
@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"engine": "tensorrt"}, "unknown inference engine"),
        ({"device": "tpu"}, "unknown inference device"),
        ({"precision": "int8"}, "unknown inference precision"),
    ],
)
def test_create_engine_rejects_unknown_options(kwargs: dict[str, str], message: str) -> None:
    with pytest.raises(EngineError, match=message):
        create_engine(MODEL_PATH, **kwargs)


def _record_builds(
    monkeypatch: pytest.MonkeyPatch, failing: set[str], candidates, no_gpu: bool = False
):
    attempts: list[tuple[str, str]] = []

    def fake_build(name, model_path, device, threads, precision, output=None):
        attempts.append((name, device))
        if name in failing or (no_gpu and device == "gpu"):
            raise EngineError(f"{name} unavailable")
        engine = FakeEngine()
        engine.name = name
        return engine

    monkeypatch.setattr(inference, "_build", fake_build)
    monkeypatch.setattr(inference, "_auto_candidates", lambda: list(candidates))
    return attempts


AUTO = [("openvino", "auto"), ("onnxruntime", "auto"), ("opencv", "auto")]


def test_auto_uses_the_first_engine_that_works(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = _record_builds(monkeypatch, {"openvino"}, AUTO)
    assert create_engine("model.onnx").name == "onnxruntime"
    assert attempts == [("openvino", "auto"), ("onnxruntime", "auto")]


def test_configured_engine_falls_back_with_a_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    attempts = _record_builds(monkeypatch, {"opencv"}, AUTO)
    with caplog.at_level(logging.WARNING):
        engine = create_engine("model.onnx", engine="opencv")
    assert engine.name == "openvino"
    assert attempts[:2] == [("opencv", "auto"), ("openvino", "auto")]
    assert "Inference engine fallback: opencv: opencv unavailable" in caplog.text


def test_cpu_device_prefers_onnxruntime(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = _record_builds(monkeypatch, set(), AUTO)
    assert create_engine("model.onnx", device="cpu").name == "onnxruntime"
    assert attempts == [("onnxruntime", "cpu")]


def test_requested_device_is_tried_on_every_engine_first(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = _record_builds(monkeypatch, {"openvino", "onnxruntime"}, AUTO, no_gpu=True)
    assert create_engine("model.onnx", device="gpu").name == "opencv"
    # gpu on every engine, then the automatic choice as the last resort.
    assert attempts == [
        ("openvino", "gpu"),
        ("onnxruntime", "gpu"),
        ("opencv", "gpu"),
        ("openvino", "auto"),
        ("onnxruntime", "auto"),
        ("opencv", "auto"),
    ]


def test_no_working_engine_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _record_builds(monkeypatch, {"openvino", "onnxruntime", "opencv"}, AUTO)
    with pytest.raises(EngineError, match="no inference engine could load the model"):
        create_engine("model.onnx")


def test_opencv_engine_is_cpu_only() -> None:
    with pytest.raises(EngineError, match="CPU only"):
        inference._build("opencv", MODEL_PATH, "gpu", 0, "auto")


def test_auto_candidates_always_end_with_opencv() -> None:
    candidates = inference._auto_candidates()
    assert candidates[-1] == ("opencv", "auto")
    assert ("onnxruntime", "auto") in candidates  # a core dependency


# --------------------------------------------------------------------------- detector + engine
def test_detector_uses_an_injected_engine_and_warms_it_up() -> None:
    engine = FakeEngine()
    detector = PersonDetector(MODEL_PATH, inference_engine=engine) if MODEL_PATH.exists() else None
    if detector is None:
        pytest.skip("model weights not downloaded")
    assert detector.loaded
    assert engine.calls == 1  # the warm-up run
    assert detector.engine_label == "fake · CPU"
    assert detector.detect(np.zeros((480, 640, 3), np.uint8)) == []
    assert engine.calls == 2


@requires_model
@pytest.mark.parametrize(
    ("engine", "message"),
    [
        (FakeEngine(error=RuntimeError("device lost")), "failed its first run"),
        (FakeEngine(output=np.zeros((11, 8400), np.float32)), "Unexpected model output shape"),
    ],
)
def test_detector_disables_detection_when_the_engine_misbehaves(
    engine: FakeEngine, message: str, caplog: pytest.LogCaptureFixture
) -> None:
    detector = PersonDetector(MODEL_PATH, inference_engine=engine)
    assert not detector.loaded
    assert detector.engine_label == ""
    assert message in caplog.text
    assert detector.detect(np.zeros((480, 640, 3), np.uint8)) == []


@requires_model
def test_detector_checks_the_class_count_at_load(caplog: pytest.LogCaptureFixture) -> None:
    detector = PersonDetector(
        MODEL_PATH, inference_engine=FakeEngine(output=np.zeros((1, 7, 8400), np.float32))
    )
    assert "Model outputs 3 classes but its metadata names 7" in caplog.text
    assert detector.postprocess(np.ones((1, 7), np.float32), 1.0, (0, 0), (64, 64, 3)) == []


# --------------------------------------------------------------------------- real engines
def _blob() -> np.ndarray:
    rng = np.random.default_rng(7)
    return rng.random((1, 3, 640, 640), dtype=np.float32)


ENGINES = [
    "onnxruntime",
    "opencv",
    pytest.param(
        "openvino",
        marks=pytest.mark.skipif(not openvino_available(), reason="OpenVINO not installed"),
    ),
]


@requires_model
@pytest.mark.parametrize("name", ENGINES)
def test_real_engines_agree_with_opencv(name: str) -> None:
    engine = inference._build(name, MODEL_PATH, "cpu", 0, "auto")
    assert engine.name == name
    assert not engine.accelerated
    blob = _blob()
    output = engine.run(blob)
    reference = inference.OpenCvEngine(MODEL_PATH).run(blob)
    assert output.shape == (1, 11, 8400)
    assert output.dtype == np.float32
    # Boxes in input pixels and class scores agree across runtimes.
    np.testing.assert_allclose(output[0, :4], reference[0, :4], atol=0.05)
    np.testing.assert_allclose(output[0, 4:], reference[0, 4:], atol=1e-3)


@requires_model
def test_default_engine_is_faster_than_opencv_choice() -> None:
    engine = create_engine(MODEL_PATH)
    assert engine.name in ("onnxruntime", "openvino")
    assert " · " in engine.label


def test_threads_option_is_accepted(tmp_path: Path) -> None:
    with pytest.raises(EngineError):
        # A missing model fails on every engine, whatever the thread count.
        create_engine(tmp_path / "missing.onnx", threads=2)
