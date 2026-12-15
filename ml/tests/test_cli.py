"""End-to-end tests of the command line, with the real model where available."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from tests.conftest import MODEL_PATH, requires_model, textured, write_video
from unishield_ml import evaluation
from unishield_ml.cli import main
from unishield_ml.dataset import load_data_yaml


class FakeDetector:
    """Stands in for the model: 'detects' fixed boxes, in the shipped model's class ids."""

    loaded = True

    def __init__(self, *_args, **_kwargs) -> None:
        from app.cv.detector import Timings
        from app.cv.taxonomy import DEFAULT_TAXONOMY

        self.taxonomy = DEFAULT_TAXONOMY
        self.timings = Timings(1.0, 10.0, 0.5)

    def detect(self, frame):
        # 640x480 frames: a correct male_violation (id 5) at the left and a wrong
        # "female" (id 6) where a compliant man stands, plus a leftover class (id 3)
        # that must be ignored.
        return [
            (64, 48, 192, 432, 0.91, 5),
            (320, 48, 448, 432, 0.83, 6),
            (500, 10, 600, 100, 0.99, 3),
        ]


def test_evaluate_end_to_end_with_fake_detector(
    make_dataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr(evaluation, "PersonDetector", FakeDetector)
    monkeypatch.setattr(evaluation, "sha256_of", lambda _p: "0" * 64)
    # male_violation at x 64-192, male_compliant at x 320-448 (in 640x480 pixels).
    labels = ["1 0.2 0.5 0.2 0.8", "0 0.6 0.5 0.2 0.8"]
    data = make_dataset({"test": {"a__000001": labels, "b__000001": labels}})
    out = tmp_path / "report"

    code = main(["evaluate", str(data), "--out", str(out), "--model", str(tmp_path / "m.onnx")])
    assert code == 0
    report = json.loads((out / "evaluation.json").read_text())
    classes = {c["name"]: c for c in report["classes"]}
    assert classes["male_violation"]["recall"] == 1.0
    assert classes["male_compliant"]["recall"] == 0.0
    assert classes["female"]["precision"] == 0.0
    assert report["policy"]["male_as_female"] == 2
    assert report["policy"]["gender_accuracy"] == 0.5
    assert report["overall"]["false_detections"] == 0  # the leftover class was ignored
    assert len(list((out / "errors").glob("*.jpg"))) == 2
    markdown = (out / "evaluation.md").read_text(encoding="utf-8")
    assert "Men detected as women | 2" in markdown
    assert "95% CI" in markdown
    printed = capsys.readouterr().out
    assert "gender correct:  50.0%" in printed


def test_evaluate_rejects_dataset_without_policy_classes(
    make_dataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr(evaluation, "PersonDetector", FakeDetector)
    data = make_dataset({"test": {"a": ["0 0.5 0.5 0.2 0.2"]}}, names=("person",))
    assert main(["evaluate", str(data), "--out", str(tmp_path / "r")]) == 1
    assert "none of the dataset classes" in capsys.readouterr().err


def test_check_and_split_commands(make_dataset, tmp_path: Path, capsys) -> None:
    data = make_dataset({"train": {"a__1": ["2 0.5 0.5 0.2 0.4"]}, "test": {"b__1": []}})
    assert main(["check", str(data)]) == 0
    assert "OK: labels are valid" in capsys.readouterr().out

    source = data.parent / "images" / "train"
    (source / "a__1.txt").write_text("2 0.5 0.5 0.2 0.4\n")
    out = tmp_path / "split"
    assert main(["split", str(source), "--out", str(out), "--ratios", "1", "0", "0"]) == 0
    assert load_data_yaml(out / "data.yaml").images("train")
    assert main(["split", str(source), "--out", str(out)]) == 1  # refuses a non-empty folder

    leaky = make_dataset({"train": {"x__1": []}, "test": {"x__2": []}})
    assert main(["check", str(leaky)]) == 2
    assert "LEAK" in capsys.readouterr().out


def test_extract_command(tmp_path: Path, capsys) -> None:
    write_video(tmp_path / "videos" / "clip.avi", [textured(i) for i in range(20)], fps=10)
    out = tmp_path / "frames"
    assert main(["extract", str(tmp_path / "videos"), "--out", str(out), "--every", "1"]) == 0
    assert len(list(out.glob("clip__*.jpg"))) == 2
    assert main(["extract", str(tmp_path / "empty-folder"), "--out", str(out)]) == 1


def test_missing_model_is_a_clean_error(tmp_path: Path, capsys) -> None:
    assert main(["info", "--model", str(tmp_path / "none.onnx")]) == 1
    assert main(["benchmark", "--model", str(tmp_path / "none.onnx"), "--runs", "1"]) == 1
    assert "could not load the model" in capsys.readouterr().err


# --------------------------------------------------------------------------- real model
@requires_model
def test_info_with_real_model(capsys) -> None:
    assert main(["info"]) == 0
    out = capsys.readouterr().out
    assert "Male_Violation      male_violation" in out
    assert "Civilian            - (ignored)" in out


@requires_model
def test_benchmark_with_real_model(capsys) -> None:
    assert main(["benchmark", "--runs", "3", "--warmup", "1", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["runs"] == 3
    assert result["stages"]["inference"]["mean_ms"] > 0
    assert result["detector_fps"] > 0


@requires_model
def test_prelabel_and_evaluate_with_real_model(make_dataset, tmp_path: Path, capsys) -> None:
    images = tmp_path / "frames"
    images.mkdir()
    for i in range(2):
        cv2.imwrite(str(images / f"blank__{i}.jpg"), np.full((480, 640, 3), 128, np.uint8))
    drafts = tmp_path / "drafts"
    assert main(["prelabel", str(images), "--out", str(drafts)]) == 0
    assert sorted(p.name for p in (drafts / "labels").glob("*.txt")) == [
        "blank__0.txt",
        "blank__1.txt",
    ]
    assert (drafts / "classes.txt").read_text().split() == [
        "male_compliant",
        "male_violation",
        "female",
    ]

    # Labelled people on synthetic images: the real model finds nobody, so recall is 0.
    data = make_dataset({"test": {"a__1": ["2 0.5 0.5 0.2 0.6"]}})
    out = tmp_path / "eval"
    assert main(["evaluate", str(data), "--model", str(MODEL_PATH), "--out", str(out)]) == 0
    report = json.loads((out / "evaluation.json").read_text())
    assert report["overall"]["missed_people"] == 1
    assert report["model"]["classes"][6] == "Female"
    assert len(report["model"]["sha256"]) == 64


@requires_model
def test_benchmark_compare_measures_every_engine(capsys) -> None:
    from unishield_ml.benchmark import engine_options

    assert main(["benchmark", "--compare", "--runs", "2", "--warmup", "1", "--json"]) == 0
    results = json.loads(capsys.readouterr().out)
    engines = {r["engine"] for r in results}
    assert len(engines) == len(results)  # no engine is measured twice
    assert "opencv · CPU" in engines
    assert "onnxruntime · CPU" in engines
    assert len(results) <= len(engine_options())


@requires_model
def test_benchmark_compare_table(capsys) -> None:
    assert main(["benchmark", "--compare", "--runs", "2", "--warmup", "1"]) == 0
    out = capsys.readouterr().out
    assert "opencv / CPU" in out  # plain console text, no middle dot
    assert "Fastest:" in out


@requires_model
def test_benchmark_with_a_chosen_engine(capsys) -> None:
    args = ["benchmark", "--runs", "2", "--warmup", "1", "--engine", "opencv", "--json"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["engine"] == "opencv · CPU"


def test_engine_options_reach_the_detector(
    make_dataset, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    seen: dict[str, object] = {}

    class RecordingDetector(FakeDetector):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            seen.update(kwargs)

    monkeypatch.setattr(evaluation, "PersonDetector", RecordingDetector)
    monkeypatch.setattr(evaluation, "sha256_of", lambda _p: "0" * 64)
    data = make_dataset({"test": {"a__000001": ["1 0.2 0.5 0.2 0.8"]}})
    args = ["evaluate", str(data), "--out", str(tmp_path / "r"), "--no-error-images"]
    assert main([*args, "--engine", "openvino", "--device", "gpu", "--precision", "f16"]) == 0
    assert seen["engine"] == "openvino"
    assert seen["device"] == "gpu"
    assert seen["precision"] == "f16"
    assert seen["threads"] == 0


def test_engine_choices_are_validated(capsys) -> None:
    with pytest.raises(SystemExit):
        main(["benchmark", "--engine", "tensorrt"])
    assert "invalid choice" in capsys.readouterr().err
