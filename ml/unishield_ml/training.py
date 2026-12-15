"""Reproducible training and ONNX export with Ultralytics.

Training needs the optional ``train`` extra (``pip install -e "ml[train]"``), which
installs Ultralytics and PyTorch. A GPU is strongly recommended; Google Colab's
free GPU is enough for YOLOv8n.

Before training, the dataset is checked (:func:`unishield_ml.splitting.check_dataset`):
label errors or leakage between splits stop the run, because a model validated
on leaked data reports scores that cannot be trusted. After training, the best
checkpoint is exported to ONNX and the export is verified the way the backend
will load it: class names from its metadata must cover the three policy roles.

Ultralytics is licensed under AGPL-3.0; see ``docs/product.md`` for what that
means for commercial distribution.
"""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.cv.model_info import load_model_info
from app.cv.taxonomy import Taxonomy
from unishield_ml.dataset import DatasetConfig, load_data_yaml
from unishield_ml.splitting import check_dataset

logger = logging.getLogger(__name__)

RECIPES = Path(__file__).resolve().parents[1] / "configs"
DEFAULT_RECIPE = RECIPES / "yolov8n-policy.yaml"
ONNX_NAME = "unishield-yolov8n.onnx"


class TrainingError(RuntimeError):
    pass


def _yolo():
    try:
        from ultralytics import YOLO
    except ImportError:
        raise TrainingError(
            'Training needs Ultralytics. Install it with: pip install -e "ml[train]"'
        ) from None
    return YOLO


def load_recipe(path: Path) -> dict[str, Any]:
    recipe = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(recipe, dict) or "model" not in recipe:
        raise TrainingError(f"{path}: a recipe is a mapping with at least a 'model' key")
    return recipe


@dataclass(slots=True)
class ExportResult:
    onnx: Path
    class_names: tuple[str, ...]
    taxonomy: Taxonomy


def verify_export(onnx: Path) -> ExportResult:
    """Load an export the way the backend does and check its classes."""
    info = load_model_info(onnx, ())
    if not info.from_metadata:
        raise TrainingError(f"{onnx} carries no class-name metadata")
    taxonomy = Taxonomy(info.class_names)
    if taxonomy.missing_roles:
        missing = ", ".join(r.value for r in taxonomy.missing_roles)
        raise TrainingError(f"the exported model has no class for: {missing}")
    if info.input_size and info.input_size != (640, 640):
        logger.warning("Exported input size is %s; the product expects 640x640", info.input_size)
    return ExportResult(onnx=onnx, class_names=info.class_names, taxonomy=taxonomy)


def export_onnx(weights: Path, out: Path | None = None, imgsz: int = 640) -> ExportResult:
    """Export a ``.pt`` checkpoint to ONNX (no NMS in the graph, static 640 input)."""
    if not weights.exists():
        raise TrainingError(f"checkpoint not found: {weights}")
    model = _yolo()(str(weights))
    exported = Path(
        model.export(format="onnx", imgsz=imgsz, dynamic=False, simplify=True, nms=False)
    )
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(exported, out)
        exported = out
    return verify_export(exported)


def write_resolved_data_yaml(config: DatasetConfig, target: Path) -> Path:
    """A copy of ``data.yaml`` with absolute paths.

    Ultralytics resolves a relative ``path`` against the current folder, not the
    YAML file's folder, so the portable ``path: .`` written by the tools would
    point to the wrong place when training is started elsewhere.
    """
    content = {
        "path": str(config.root),
        **{split: str(folder) for split, folder in config.splits.items()},
        "names": dict(enumerate(config.names)),
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(content, sort_keys=False), encoding="utf-8")
    return target


@dataclass(slots=True)
class TrainingResult:
    run_dir: Path
    best: Path
    export: ExportResult


def train(
    data: Path,
    out_dir: Path,
    name: str,
    recipe_path: Path = DEFAULT_RECIPE,
    overrides: dict[str, Any] | None = None,
    allow_leakage: bool = False,
) -> TrainingResult:
    config = load_data_yaml(data)
    roles = Taxonomy(config.names)
    if roles.missing_roles:
        missing = ", ".join(r.value for r in roles.missing_roles)
        raise TrainingError(f"the dataset has no class for: {missing}")
    for split in ("train", "val"):
        if split not in config.splits:
            raise TrainingError(f"{data} must define a '{split}' split")

    report = check_dataset(config)
    if report.label_errors or report.unreadable_images:
        raise TrainingError(
            f"fix {len(report.label_errors)} label errors and "
            f"{len(report.unreadable_images)} unreadable images first "
            f"(python -m unishield_ml check {data})"
        )
    leaks = len(report.clips_in_several_splits) + len(report.cross_split_duplicates)
    if leaks and not allow_leakage:
        raise TrainingError(
            f"{leaks} leaks between splits (python -m unishield_ml check {data}); "
            "re-split by clip, or pass --allow-leakage to train anyway"
        )

    recipe = load_recipe(recipe_path)
    recipe.update(overrides or {})
    start = recipe.pop("model")
    imgsz = int(recipe.get("imgsz", 640))

    out_dir = out_dir.resolve()
    resolved = write_resolved_data_yaml(config, out_dir / f"{name}-data.yaml")
    model = _yolo()(start)
    model.train(data=str(resolved), project=str(out_dir), name=name, exist_ok=False, **recipe)
    run_dir = Path(model.trainer.save_dir)
    best = run_dir / "weights" / "best.pt"
    if not best.exists():
        raise TrainingError(f"training finished without {best}")
    export = export_onnx(best, run_dir / "weights" / ONNX_NAME, imgsz=imgsz)
    return TrainingResult(run_dir=run_dir, best=best, export=export)
