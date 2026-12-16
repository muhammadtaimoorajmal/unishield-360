#!/usr/bin/env python3
"""Download the models UniShield 360 runs, and verify their SHA-256 checksums.

Model files are not stored in git. Each file below is downloaded from a pinned
location (a tagged release or a fixed Hugging Face commit) and checked against its
SHA-256 checksum before it is used, so a changed or corrupted file is never loaded.

Bundles
-------
``general``
    What the standard pipeline needs on any computer: the YOLOX person detectors
    (Apache-2.0, Megvii) and the 8-bit SigLIP image encoder (Apache-2.0, Google)
    that recognises gender and clothing on a CPU. About 120 MB.
``gpu``
    The FP16 SigLIP image encoder, used on Intel GPUs and NPUs through OpenVINO
    (about four times faster than the CPU). 186 MB.
``text``
    The SigLIP text encoder and tokenizer. Only needed to use uniform descriptions
    other than the built-in ones (see ``UNISHIELD_UNIFORM_TOP``). About 225 MB.
``accurate``
    YOLOX-S, a larger person detector for distant or small people. 36 MB.
``custom``
    The project's own YOLOv8n model (``UNISHIELD_DETECTOR=custom``) and its
    PyTorch checkpoints, from the project's GitHub release.

Usage (from the repository root)::

    python scripts/download_models.py                  # general + gpu
    python scripts/download_models.py general          # CPU-only machines and Docker
    python scripts/download_models.py general text     # several bundles
    python scripts/download_models.py all              # everything
    python scripts/download_models.py --list           # show the catalogue
    python scripts/download_models.py --dest /opt/m    # another models folder

Only the Python standard library is used, so this runs before anything is installed
(for example in a Docker build stage).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEST = REPO_ROOT / "models"

YOLOX = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0"
# Xenova's ONNX export of google/siglip-base-patch16-224, pinned to one commit.
SIGLIP = (
    "https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/"
    "4649052661e53c7000355844105f8a1792088239"
)
CUSTOM = "https://github.com/muhammadtaimoorajmal/unishield-360/releases/download/models-r17"


@dataclass(frozen=True)
class ModelFile:
    #: Path below the models folder (or the repository root for ``custom`` files).
    path: str
    url: str
    sha256: str
    size_mb: float
    bundle: str
    licence: str


CATALOGUE: tuple[ModelFile, ...] = (
    ModelFile(
        "yolox/yolox_nano.onnx",
        f"{YOLOX}/yolox_nano.onnx",
        "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d",
        3.7,
        "general",
        "Apache-2.0 (Megvii YOLOX)",
    ),
    ModelFile(
        "yolox/yolox_tiny.onnx",
        f"{YOLOX}/yolox_tiny.onnx",
        "427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7",
        20.2,
        "general",
        "Apache-2.0 (Megvii YOLOX)",
    ),
    ModelFile(
        "yolox/yolox_s.onnx",
        f"{YOLOX}/yolox_s.onnx",
        "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063",
        35.9,
        "accurate",
        "Apache-2.0 (Megvii YOLOX)",
    ),
    ModelFile(
        "siglip-base-patch16-224/vision_model_fp16.onnx",
        f"{SIGLIP}/onnx/vision_model_fp16.onnx",
        "7287a8e9cbf4f2eedd66e8dc5cf584be03108f4e4a24331879ac6ef7ac7c878f",
        186.1,
        "gpu",
        "Apache-2.0 (Google SigLIP)",
    ),
    ModelFile(
        "siglip-base-patch16-224/vision_model_int8.onnx",
        f"{SIGLIP}/onnx/vision_model_int8.onnx",
        "6d00762fcb4aef9bdee1b886fcccc7df466f9eae321e180f97d88e24fa13ac72",
        94.1,
        "general",
        "Apache-2.0 (Google SigLIP)",
    ),
    ModelFile(
        "siglip-base-patch16-224/text_model_fp16.onnx",
        f"{SIGLIP}/onnx/text_model_fp16.onnx",
        "ebffbfd71ae11b3f9df5233095815953f44b02ca241c317722edd8c49a9de0f6",
        220.9,
        "text",
        "Apache-2.0 (Google SigLIP)",
    ),
    ModelFile(
        "siglip-base-patch16-224/tokenizer.json",
        f"{SIGLIP}/tokenizer.json",
        "4a17c975210be5ab4c36b47d8dae4eefb866dbfb1e676e394aad85dc30a3ae08",
        2.4,
        "text",
        "Apache-2.0 (Google SigLIP)",
    ),
    ModelFile(
        "ml/weights/unishield-yolov8n.onnx",
        f"{CUSTOM}/unishield-yolov8n.onnx",
        "c19dfb4e087153bb5beba11a2d4dac252821dcfc2f78a55fdc339e6a7b90f76d",
        12.3,
        "custom",
        "AGPL-3.0 (trained with Ultralytics YOLOv8)",
    ),
    ModelFile(
        "ml/weights/unishield-yolov8n.pt",
        f"{CUSTOM}/unishield-yolov8n.pt",
        "836cc48f382a71bd3dc180c59ad3e9ce5ab52bcbe1ecd4502f61d2a670825e5c",
        6.3,
        "custom-training",
        "AGPL-3.0 (trained with Ultralytics YOLOv8)",
    ),
    ModelFile(
        "ml/weights/unishield-yolov8n-last.pt",
        f"{CUSTOM}/unishield-yolov8n-last.pt",
        "ea2457181982e06d61056362abe23e204ab725e51dec14f1c9231f9bf362f9b3",
        6.3,
        "custom-training",
        "AGPL-3.0 (trained with Ultralytics YOLOv8)",
    ),
)

BUNDLES: tuple[str, ...] = ("general", "gpu", "text", "accurate", "custom", "custom-training")
DEFAULT_BUNDLES: tuple[str, ...] = ("general", "gpu")


def target_path(item: ModelFile, dest: Path) -> Path:
    """Where a file is stored: custom weights live in ``ml/weights`` as before."""
    if item.bundle.startswith("custom"):
        return REPO_ROOT / item.path
    return dest / item.path


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(item: ModelFile, dest: Path, force: bool = False) -> bool:
    target = target_path(item, dest)
    if target.exists() and not force:
        if sha256_of(target) == item.sha256:
            print(f"[ok]       {item.path} already present and verified")
            return True
        print(f"[mismatch] {item.path} exists but its checksum differs; downloading again")

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    print(f"[download] {item.path} ({item.size_mb:.0f} MB)")
    try:
        request = urllib.request.Request(item.url, headers={"User-Agent": "unishield-models"})
        with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
    except Exception as exc:  # network errors, HTTP errors
        partial.unlink(missing_ok=True)
        print(f"[error]    could not download {item.path}: {exc}", file=sys.stderr)
        return False

    actual = sha256_of(partial)
    if actual != item.sha256:
        partial.unlink(missing_ok=True)
        print(
            f"[error]    checksum mismatch for {item.path}: expected {item.sha256}, got {actual}",
            file=sys.stderr,
        )
        return False
    partial.replace(target)
    print(f"[ok]       {item.path} downloaded and verified")
    return True


def select(bundles: list[str]) -> list[ModelFile]:
    wanted = set(BUNDLES) if "all" in bundles else set(bundles)
    unknown = wanted - set(BUNDLES)
    if unknown:
        raise SystemExit(f"unknown bundle(s): {', '.join(sorted(unknown))}; use {BUNDLES}")
    return [item for item in CATALOGUE if item.bundle in wanted]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n")[0],
        epilog="Bundles: " + ", ".join(BUNDLES) + ", all",
    )
    parser.add_argument(
        "bundles", nargs="*", default=list(DEFAULT_BUNDLES), help="bundles to download"
    )
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="models folder")
    parser.add_argument("--force", action="store_true", help="download files already present")
    parser.add_argument("--list", action="store_true", help="list the catalogue and exit")
    args = parser.parse_args(argv)

    if args.list:
        for item in CATALOGUE:
            print(f"{item.bundle:16} {item.size_mb:7.1f} MB  {item.path}  [{item.licence}]")
        return 0

    selected = select(args.bundles)
    results = [fetch(item, args.dest, args.force) for item in selected]
    if all(results):
        print(f"\n{len(selected)} file(s) ready in {args.dest.resolve()}")
        return 0
    print("\nSome files could not be downloaded; see the errors above.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
