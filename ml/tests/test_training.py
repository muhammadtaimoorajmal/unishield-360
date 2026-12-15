"""Training orchestration, with a fake Ultralytics so the tests need no PyTorch.

The real library is exercised by a manual smoke run (docs/model-evaluation.md).
"""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import ClassVar

import pytest

from tests.onnx_helpers import fake_onnx
from unishield_ml import training
from unishield_ml.cli import main
from unishield_ml.dataset import load_data_yaml
from unishield_ml.training import TrainingError, export_onnx, load_recipe, train, verify_export


class FakeYOLO:
    calls: ClassVar[list[tuple[str, object]]] = []
    export_names = "{0: 'male_compliant', 1: 'male_violation', 2: 'female'}"

    def __init__(self, weights: str) -> None:
        self.weights = weights
        FakeYOLO.calls.append(("init", weights))

    def train(self, **kwargs) -> None:
        FakeYOLO.calls.append(("train", kwargs))
        save_dir = Path(kwargs["project"]) / kwargs["name"]
        (save_dir / "weights").mkdir(parents=True)
        (save_dir / "weights" / "best.pt").write_bytes(b"pt")
        self.trainer = types.SimpleNamespace(save_dir=save_dir)

    def export(self, **kwargs) -> str:
        FakeYOLO.calls.append(("export", kwargs))
        target = Path(self.weights).with_suffix(".onnx")
        target.write_bytes(fake_onnx({"names": FakeYOLO.export_names, "imgsz": "[640, 640]"}))
        return str(target)


@pytest.fixture
def fake_ultralytics(monkeypatch: pytest.MonkeyPatch):
    FakeYOLO.calls = []
    FakeYOLO.export_names = "{0: 'male_compliant', 1: 'male_violation', 2: 'female'}"
    module = types.ModuleType("ultralytics")
    module.YOLO = FakeYOLO
    monkeypatch.setitem(sys.modules, "ultralytics", module)
    return FakeYOLO


def _dataset(make_dataset):
    return make_dataset(
        {
            "train": {"clipA__1": ["0 0.5 0.5 0.2 0.4"], "clipB__1": ["2 0.5 0.5 0.2 0.4"]},
            "val": {"clipC__1": ["1 0.5 0.5 0.2 0.4"]},
        }
    )


def test_recipe_is_valid() -> None:
    recipe = load_recipe(training.DEFAULT_RECIPE)
    assert recipe["model"] == "yolov8n.pt"
    assert recipe["imgsz"] == 640
    assert recipe["seed"] == 0


def test_bad_recipe(tmp_path: Path) -> None:
    (tmp_path / "r.yaml").write_text("epochs: 3\n")
    with pytest.raises(TrainingError, match="'model'"):
        load_recipe(tmp_path / "r.yaml")


def test_train_runs_recipe_and_verifies_export(
    fake_ultralytics, make_dataset, tmp_path: Path
) -> None:
    data = _dataset(make_dataset)
    result = train(data, tmp_path / "runs", "smoke", overrides={"epochs": 2, "device": "cpu"})
    init, train_call, _init_export, export_call = fake_ultralytics.calls
    assert init == ("init", "yolov8n.pt")
    kwargs = train_call[1]
    assert kwargs["epochs"] == 2 and kwargs["device"] == "cpu"
    assert Path(kwargs["project"]).is_absolute()
    # Ultralytics gets a copy of data.yaml with absolute paths.
    resolved = load_data_yaml(Path(kwargs["data"]))
    assert resolved.root == data.parent.resolve()
    assert resolved.splits["train"] == data.parent.resolve() / "images" / "train"
    assert resolved.names == ("male_compliant", "male_violation", "female")
    assert "model" not in kwargs
    assert export_call[1] == {
        "format": "onnx",
        "imgsz": 640,
        "dynamic": False,
        "simplify": True,
        "nms": False,
    }
    assert result.export.onnx.name == "unishield-yolov8n.onnx"
    assert result.export.taxonomy.policy_class_ids == (0, 1, 2)


def test_train_refuses_leakage_and_missing_classes(
    fake_ultralytics, make_dataset, tmp_path: Path
) -> None:
    leaky = make_dataset(
        {"train": {"clipA__1": ["0 0.5 0.5 0.2 0.4"]}, "val": {"clipA__2": ["2 0.5 0.5 0.2 0.4"]}}
    )
    with pytest.raises(TrainingError, match="leaks between splits"):
        train(leaky, tmp_path / "runs", "leaky")
    train(leaky, tmp_path / "runs", "leaky", allow_leakage=True)  # explicit override works


def test_train_refuses_incomplete_datasets(fake_ultralytics, make_dataset, tmp_path) -> None:
    only_people = make_dataset({"train": {"a": []}, "val": {"b": []}}, names=("person",))
    with pytest.raises(TrainingError, match="no class for"):
        train(only_people, tmp_path / "runs", "x")


def test_train_needs_a_validation_split(fake_ultralytics, make_dataset, tmp_path) -> None:
    data = make_dataset({"train": {"a": ["0 0.5 0.5 0.2 0.4"]}})
    with pytest.raises(TrainingError, match="'val' split"):
        train(data, tmp_path / "runs", "x")


def test_train_refuses_label_errors(fake_ultralytics, make_dataset, tmp_path) -> None:
    data = make_dataset({"train": {"a__1": ["7 0.5 0.5 0.2 0.4"]}, "val": {"b__1": []}})
    with pytest.raises(TrainingError, match="label errors"):
        train(data, tmp_path / "runs", "x")


def test_export_verification(fake_ultralytics, tmp_path: Path) -> None:
    weights = tmp_path / "best.pt"
    weights.write_bytes(b"pt")
    result = export_onnx(weights, tmp_path / "out" / "model.onnx")
    assert result.onnx == tmp_path / "out" / "model.onnx"

    fake_ultralytics.export_names = "{0: 'person'}"
    with pytest.raises(TrainingError, match="no class for"):
        export_onnx(weights)
    with pytest.raises(TrainingError, match="not found"):
        export_onnx(tmp_path / "missing.pt")

    plain = tmp_path / "plain.onnx"
    plain.write_bytes(fake_onnx({"task": "detect"}))
    with pytest.raises(TrainingError, match="no class-name metadata"):
        verify_export(plain)


def test_cli_train_and_export(fake_ultralytics, make_dataset, tmp_path: Path, capsys) -> None:
    data = _dataset(make_dataset)
    code = main(
        ["train", str(data), "--out", str(tmp_path / "runs"), "--name", "cli", "--epochs", "1"]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "ONNX model:" in out and "evaluate" in out

    onnx = tmp_path / "runs" / "cli" / "weights" / "unishield-yolov8n.onnx"
    assert main(["export", str(onnx)]) == 0
    assert "all three policy roles are present" in capsys.readouterr().out


def test_missing_ultralytics_is_explained(
    monkeypatch: pytest.MonkeyPatch, make_dataset, capsys
) -> None:
    monkeypatch.setitem(sys.modules, "ultralytics", None)  # makes the import fail
    assert main(["train", str(_dataset(make_dataset))]) == 1
    assert 'pip install -e "ml[train]"' in capsys.readouterr().err
