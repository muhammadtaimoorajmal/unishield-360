"""Command line: ``python -m unishield_ml <command> --help``."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from app.core.config import REPO_ROOT
from app.cv.inference import DEVICE_NAMES, ENGINE_NAMES, PRECISIONS
from app.cv.model_info import load_model_info
from app.cv.taxonomy import DEFAULT_CLASS_NAMES, POLICY_CLASS_NAMES, Taxonomy
from unishield_ml import __version__
from unishield_ml.dataset import SPLITS, list_videos, load_data_yaml

DEFAULT_MODEL = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"
DEFAULT_RECIPE = REPO_ROOT / "ml" / "configs" / "yolov8n-policy.yaml"
DATASETS = REPO_ROOT / "ml" / "datasets"
RUNS = REPO_ROOT / "ml" / "runs"


def _progress(label: str):
    def report(done: int, total: int) -> None:
        if done == total or done % 25 == 0:
            print(f"\r{label}: {done}/{total}", end="\n" if done == total else "", flush=True)

    return report


def _engine_options(args: argparse.Namespace) -> dict[str, object]:
    return {
        "engine": args.engine,
        "device": args.device,
        "threads": args.threads,
        "precision": args.precision,
    }


def _plain(label: str) -> str:
    """Engine label for the console, which may not show the middle dot."""
    return label.replace(" · ", " / ")


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


# --------------------------------------------------------------------------- commands
def cmd_info(args: argparse.Namespace) -> int:
    from unishield_ml.evaluation import sha256_of

    model: Path = args.model
    if not model.exists():
        print(f"Model not found: {model}\nRun: python scripts/download_weights.py", file=sys.stderr)
        return 1
    info = load_model_info(model, DEFAULT_CLASS_NAMES)
    taxonomy = Taxonomy(info.class_names)
    print(f"Model       {model}")
    print(f"SHA-256     {sha256_of(model)}")
    print(f"Task        {info.task or 'unknown'} | input {info.input_size or 'unknown'}")
    print(
        f"Exported    {info.exported_at or 'unknown'} | Ultralytics {info.framework_version or '?'}"
    )
    print(f"Trained on  {info.description or 'unknown'}")
    print(f"Class names {'from model metadata' if info.from_metadata else 'DEFAULT (no metadata)'}")
    print()
    print("  id  class               policy role")
    for class_id, name in enumerate(taxonomy.class_names):
        role = taxonomy.meaning(class_id).role
        print(f"  {class_id:>2}  {name:<18}  {role.value if role else '- (ignored)'}")
    if taxonomy.missing_roles:
        missing = ", ".join(r.value for r in taxonomy.missing_roles)
        print(f"\nWARNING: no class for {missing}")
    return 0


def cmd_capture(args: argparse.Namespace) -> int:
    from unishield_ml.frames import capture_frames

    source: int | str = int(args.source) if args.source.isdigit() else args.source
    print(f"Capturing from {source!r} every {args.every}s into {args.out} (Ctrl+C stops)")
    saved = capture_frames(
        source,
        args.out,
        every_seconds=args.every,
        count=args.count,
        duration_seconds=args.duration,
        session=args.session,
    )
    print(f"Saved {len(saved)} frames to {args.out}")
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    from unishield_ml.frames import extract_frames

    videos = list_videos(args.videos)
    if not videos:
        print(f"No videos found in {args.videos}", file=sys.stderr)
        return 1
    total = 0
    for video in videos:
        saved, stats = extract_frames(
            video,
            args.out,
            every_seconds=args.every,
            min_sharpness=args.min_sharpness,
            min_hash_distance=args.min_difference,
            max_frames=args.max_per_video,
        )
        total += len(saved)
        print(
            f"{video.name}: kept {stats.kept} of {stats.considered} sampled frames "
            f"({stats.blurry} blurry, {stats.duplicates} near-duplicates)"
        )
    print(f"Saved {total} frames to {args.out}")
    return 0


def cmd_prelabel(args: argparse.Namespace) -> int:
    from unishield_ml.prelabel import prelabel

    counts = prelabel(
        args.images,
        args.out,
        args.model,
        conf_threshold=args.conf,
        progress=_progress("Drafting"),
        engine_options=_engine_options(args),
    )
    print(f"Draft labels written to {args.out}")
    for name in POLICY_CLASS_NAMES:
        print(f"  {name:<16} {counts.get(name, 0)}")
    print(
        "\nNext: open the folder in Label Studio, CVAT or Roboflow (YOLO format), correct every\n"
        "image, then export it back. Uncorrected drafts must not be used for evaluation."
    )
    return 0


def cmd_split(args: argparse.Namespace) -> int:
    from unishield_ml.splitting import split_dataset

    if args.out.exists() and any(args.out.iterdir()):
        print(f"{args.out} is not empty; choose a new folder", file=sys.stderr)
        return 1
    summary = split_dataset(args.source, args.out, ratios=args.ratios, seed=args.seed)
    print(f"Dataset written to {args.out} (data.yaml, classes.txt)")
    for split in SPLITS:
        objects = ", ".join(f"{k} {v}" for k, v in sorted(summary.objects[split].items())) or "none"
        print(
            f"  {split:<5} {summary.images[split]:>5} images from {summary.groups[split]:>3} clips"
            f" | {objects}"
        )
    if summary.single_frame_groups:
        print(
            f"\nNote: {summary.single_frame_groups} images have no '<clip>__' prefix and were "
            "treated as separate clips. Frames from one clip must share a prefix to stay together."
        )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    from unishield_ml.splitting import check_dataset

    config = load_data_yaml(args.data)
    report = check_dataset(config, max_hash_distance=args.max_distance)
    print(f"Dataset {args.data} | classes: {', '.join(config.names)}")
    unmapped = [n for n, r in zip(config.names, config.roles(), strict=True) if r is None]
    if unmapped:
        print(f"  classes without a policy role (ignored in evaluation): {', '.join(unmapped)}")
    for split, count in report.images.items():
        objects = ", ".join(f"{k} {v}" for k, v in sorted(report.objects[split].items())) or "none"
        print(
            f"  {split:<5} {count:>5} images ({report.background_images[split]} without people)"
            f" | {objects}"
        )
    for error in report.label_errors[:20]:
        print(f"  LABEL ERROR {error}")
    for image in report.unreadable_images[:20]:
        print(f"  UNREADABLE  {image}")
    for clip, splits in list(report.clips_in_several_splits.items())[:20]:
        print(f"  LEAK        clip '{clip}' appears in {' and '.join(splits)}")
    for pair in report.cross_split_duplicates[:20]:
        print(f"  DUPLICATE   {pair.first.name} ~ {pair.second.name} (distance {pair.distance})")
    if report.ok:
        print("OK: labels are valid and no leakage between splits was found.")
        return 0
    print(
        f"\nProblems: {len(report.label_errors)} label errors, "
        f"{len(report.unreadable_images)} unreadable images, "
        f"{len(report.clips_in_several_splits)} clips in several splits, "
        f"{len(report.cross_split_duplicates)} near-duplicate pairs across splits."
    )
    return 2


def cmd_evaluate(args: argparse.Namespace) -> int:
    from unishield_ml.evaluation import evaluate, render_summary, write_reports

    config = load_data_yaml(args.data)
    out = args.out or RUNS / f"eval-{_stamp()}"
    run = evaluate(
        config,
        args.split,
        args.model,
        conf_threshold=args.conf,
        nms_iou=args.iou,
        errors_dir=None if args.no_error_images else out / "errors",
        progress=_progress("Evaluating"),
        engine_options=_engine_options(args),
    )
    json_path, md_path = write_reports(run, out)
    print()
    print(render_summary(run))
    print(f"\nFull report: {md_path}\nData:        {json_path}")
    if run.error_images:
        print(f"Mistakes:    {len(run.error_images)} images in {out / 'errors'}")
    return 0


def _benchmark_comparison(args: argparse.Namespace) -> int:
    from unishield_ml.benchmark import engine_options, run_benchmark

    results = []
    for engine, device in engine_options():
        options = {**_engine_options(args), "engine": engine, "device": device}
        result = run_benchmark(
            args.model,
            source=args.source,
            runs=args.runs,
            warmup=args.warmup,
            frame_size=(args.width, args.height),
            **options,
        )
        # A requested device that failed falls back to another engine: skip duplicates.
        if result.engine in {r.engine for r in results}:
            continue
        results.append(result)
    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2))
        return 0
    first = results[0]
    print(
        f"Model     {first.model} | frames {first.frame_size[0]}x{first.frame_size[1]}"
        f" ({first.source}) | {first.runs} runs each"
    )
    print(f"Machine   {first.cpu}")
    print(f"{'Engine and device':<52} {'network':>8} {'total':>8} {'p95':>8} {'fps':>7}")
    baseline = first.total.mean
    for r in sorted(results, key=lambda r: r.total.mean):
        speedup = baseline / r.total.mean if r.total.mean else 0.0
        print(
            f"{_plain(r.engine):<52} {r.inference.mean:>6.1f}ms {r.total.mean:>6.1f}ms "
            f"{r.total.p95:>6.1f}ms {r.model_fps:>7.1f}  x{speedup:.1f}"
        )
    best = min(results, key=lambda r: r.total.mean)
    print(f"\nFastest: {_plain(best.engine)}. 'auto' picks it when the backend starts.")
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from unishield_ml.benchmark import run_benchmark

    if args.compare:
        return _benchmark_comparison(args)
    result = run_benchmark(
        args.model,
        source=args.source,
        runs=args.runs,
        warmup=args.warmup,
        frame_size=(args.width, args.height),
        **_engine_options(args),
    )
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return 0
    print(
        f"Model     {result.model} | frames {result.frame_size[0]}x{result.frame_size[1]}"
        f" ({result.source}) | {result.runs} runs"
    )
    print(f"Machine   {result.cpu}")
    print(f"Engine    {_plain(result.engine)} | OpenCV {result.opencv}")
    print("Stage            mean      p50      p95   (ms)")
    for name, stage in (
        ("pre-processing", result.preprocess),
        ("network", result.inference),
        ("decode + NMS", result.postprocess),
        ("total", result.total),
    ):
        print(f"{name:<14} {stage.mean:>7.1f}  {stage.p50:>7.1f}  {stage.p95:>7.1f}")
    print(f"Detector throughput: {result.model_fps:.1f} frames per second")
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    from unishield_ml.evaluation import sha256_of
    from unishield_ml.training import train

    overrides = {
        key: value
        for key, value in (("epochs", args.epochs), ("device", args.device), ("batch", args.batch))
        if value is not None
    }
    if args.start:
        overrides["model"] = args.start
    result = train(
        args.data,
        args.out,
        args.name or f"train-{_stamp()}",
        recipe_path=args.recipe,
        overrides=overrides,
        allow_leakage=args.allow_leakage,
    )
    onnx = result.export.onnx
    print(f"\nTraining run:  {result.run_dir}")
    print(f"Checkpoint:    {result.best}")
    print(f"ONNX model:    {onnx}")
    print(f"SHA-256:       {sha256_of(onnx)}")
    print(f"Classes:       {result.export.taxonomy.describe()}")
    print(f"\nNext: python -m unishield_ml evaluate {args.data} --split test --model {onnx}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from unishield_ml.evaluation import sha256_of
    from unishield_ml.training import export_onnx, verify_export

    if args.weights.suffix.lower() == ".onnx":
        result = verify_export(args.weights)
    else:
        result = export_onnx(args.weights, args.out, imgsz=args.imgsz)
    print(f"ONNX model: {result.onnx}")
    print(f"SHA-256:    {sha256_of(result.onnx)}")
    print(f"Classes:    {result.taxonomy.describe()}")
    print("The backend can load this model: all three policy roles are present.")
    return 0


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="unishield_ml",
        description="UniShield 360 model tooling: capture, label, split, check, evaluate, "
        "benchmark.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_model(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="ONNX model file")

    def with_engine(p: argparse.ArgumentParser) -> None:
        group = p.add_argument_group("inference engine (as UNISHIELD_INFERENCE_* in the backend)")
        group.add_argument("--engine", default="auto", choices=ENGINE_NAMES)
        group.add_argument("--device", default="auto", choices=DEVICE_NAMES)
        group.add_argument(
            "--threads", type=int, default=0, help="CPU threads (0 = engine default)"
        )
        group.add_argument("--precision", default="auto", choices=PRECISIONS, help="GPU precision")

    p = sub.add_parser("info", help="show the model's classes and their policy roles")
    with_model(p)
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("capture", help="save frames from a webcam or IP camera")
    p.add_argument("--source", default="0", help="camera index (0) or stream URL")
    p.add_argument("--out", type=Path, default=DATASETS / "raw", help="output folder")
    p.add_argument("--every", type=float, default=2.0, help="seconds between frames")
    p.add_argument("--count", type=int, help="stop after this many frames")
    p.add_argument("--duration", type=float, help="stop after this many seconds")
    p.add_argument("--session", help="name for this recording (keeps its frames together)")
    p.set_defaults(func=cmd_capture)

    p = sub.add_parser("extract", help="extract sharp, distinct frames from video clips")
    p.add_argument("videos", type=Path, help="a video file or a folder of videos")
    p.add_argument("--out", type=Path, default=DATASETS / "raw", help="output folder")
    p.add_argument("--every", type=float, default=1.0, help="seconds between sampled frames")
    p.add_argument("--min-sharpness", type=float, default=50.0, help="skip blurrier frames")
    p.add_argument(
        "--min-difference", type=int, default=6, help="skip frames this similar to the last kept"
    )
    p.add_argument("--max-per-video", type=int, help="keep at most this many frames per clip")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("prelabel", help="draft labels with the model for a person to correct")
    p.add_argument("images", type=Path, help="folder of images")
    p.add_argument("--out", type=Path, default=DATASETS / "drafts", help="output folder")
    p.add_argument("--conf", type=float, default=0.25, help="minimum confidence for a draft box")
    with_model(p)
    with_engine(p)
    p.set_defaults(func=cmd_prelabel)

    p = sub.add_parser("split", help="split a labelled folder into train/val/test by clip")
    p.add_argument("source", type=Path, help="folder with images and YOLO labels")
    p.add_argument("--out", type=Path, required=True, help="new dataset folder")
    p.add_argument(
        "--ratios", type=float, nargs=3, default=(0.7, 0.15, 0.15), metavar=("TRAIN", "VAL", "TEST")
    )
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("check", help="validate a dataset and look for leakage between splits")
    p.add_argument("data", type=Path, help="data.yaml")
    p.add_argument(
        "--max-distance", type=int, default=4, help="hash distance that counts as a duplicate"
    )
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("evaluate", help="measure the model on a labelled split")
    p.add_argument("data", type=Path, help="data.yaml")
    p.add_argument("--split", default="test", choices=SPLITS)
    p.add_argument("--conf", type=float, default=0.4, help="operating confidence (as deployed)")
    p.add_argument("--iou", type=float, default=0.4, help="NMS IoU (as deployed)")
    p.add_argument("--out", type=Path, help="report folder (default ml/runs/eval-<time>)")
    p.add_argument("--no-error-images", action="store_true", help="do not save mistake images")
    with_model(p)
    with_engine(p)
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("train", help="train a detector with Ultralytics (needs ml[train])")
    p.add_argument("data", type=Path, help="data.yaml with train and val splits")
    p.add_argument("--recipe", type=Path, default=DEFAULT_RECIPE, help="training recipe YAML")
    p.add_argument("--start", help="starting weights (overrides the recipe's model)")
    p.add_argument("--epochs", type=int)
    p.add_argument("--batch", type=int)
    p.add_argument("--device", help="e.g. 0 for the first GPU, or cpu")
    p.add_argument("--out", type=Path, default=RUNS, help="folder for training runs")
    p.add_argument("--name", help="run name (default train-<time>)")
    p.add_argument(
        "--allow-leakage", action="store_true", help="train even if splits share clips or images"
    )
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("export", help="export a .pt checkpoint to ONNX, or verify an .onnx")
    p.add_argument("weights", type=Path, help=".pt checkpoint or .onnx model")
    p.add_argument("--out", type=Path, help="where to write the ONNX file")
    p.add_argument("--imgsz", type=int, default=640)
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("benchmark", help="measure detection speed on this machine")
    p.add_argument("--source", type=Path, help="video, image or image folder (default synthetic)")
    p.add_argument("--runs", type=int, default=100)
    p.add_argument("--warmup", type=int, default=10)
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument(
        "--compare", action="store_true", help="measure every engine and device available here"
    )
    with_model(p)
    with_engine(p)
    p.set_defaults(func=cmd_benchmark)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    # Never crash on a console that cannot show a character (e.g. Windows code pages).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
