#!/usr/bin/env python3
"""Download the project's own YOLOv8n model (kept for compatibility).

Since v0.11.0 every model is listed in ``scripts/download_models.py``. This script
downloads the ``custom`` bundle (``--all`` adds the PyTorch checkpoints) and accepts
the same options as before::

    python scripts/download_weights.py            # runtime model only (ONNX)
    python scripts/download_weights.py --all      # ONNX + PyTorch checkpoints
    python scripts/download_weights.py --force    # re-download even if present
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import download_models


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--all", action="store_true", help="also download the checkpoints")
    parser.add_argument("--force", action="store_true", help="download files already present")
    args = parser.parse_args()
    bundles = ["custom", "custom-training"] if args.all else ["custom"]
    return download_models.main([*bundles, *(["--force"] if args.force else [])])


if __name__ == "__main__":
    raise SystemExit(main())
