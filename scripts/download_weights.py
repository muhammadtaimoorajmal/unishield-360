#!/usr/bin/env python3
"""Download the UniShield 360 model weights from GitHub Releases.

Model weights are not stored in git. They are published as assets of a dedicated
GitHub Release and verified against pinned SHA-256 checksums after download.

Usage (from the repository root):
    python scripts/download_weights.py            # runtime model only (ONNX)
    python scripts/download_weights.py --all      # ONNX + PyTorch checkpoints
    python scripts/download_weights.py --force    # re-download even if present
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path

REPO = "muhammadtaimoorajmal/unishield-360"
RELEASE_TAG = "models-r17"
BASE_URL = f"https://github.com/{REPO}/releases/download/{RELEASE_TAG}"
WEIGHTS_DIR = Path(__file__).resolve().parents[1] / "ml" / "weights"

# name -> (sha256, required for runtime)
ASSETS: dict[str, tuple[str, bool]] = {
    "unishield-yolov8n.onnx": ("c19dfb4e087153bb5beba11a2d4dac252821dcfc2f78a55fdc339e6a7b90f76d", True),
    "unishield-yolov8n.pt": ("836cc48f382a71bd3dc180c59ad3e9ce5ab52bcbe1ecd4502f61d2a670825e5c", False),
    "unishield-yolov8n-last.pt": ("ea2457181982e06d61056362abe23e204ab725e51dec14f1c9231f9bf362f9b3", False),
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(name: str, expected_sha: str, force: bool) -> bool:
    target = WEIGHTS_DIR / name
    if target.exists() and not force:
        if sha256_of(target) == expected_sha:
            print(f"[ok]       {name} already present and verified")
            return True
        print(f"[mismatch] {name} exists but checksum differs; re-downloading")

    url = f"{BASE_URL}/{name}"
    partial = target.with_suffix(target.suffix + ".part")
    print(f"[download] {url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, partial.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
    except Exception as exc:  # network errors, 404, etc.
        partial.unlink(missing_ok=True)
        print(f"[error]    could not download {name}: {exc}", file=sys.stderr)
        return False

    actual_sha = sha256_of(partial)
    if actual_sha != expected_sha:
        partial.unlink(missing_ok=True)
        print(f"[error]    checksum mismatch for {name}: expected {expected_sha}, got {actual_sha}", file=sys.stderr)
        return False

    partial.replace(target)
    print(f"[ok]       {name} downloaded and verified")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true", help="also download the PyTorch training checkpoints")
    parser.add_argument("--force", action="store_true", help="re-download files that are already present")
    args = parser.parse_args()

    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    selected = {name: sha for name, (sha, runtime) in ASSETS.items() if runtime or args.all}
    results = [download(name, sha, args.force) for name, sha in selected.items()]
    if all(results):
        print(f"\nAll weights are ready in {WEIGHTS_DIR}")
        return 0
    print("\nSome weights could not be downloaded. See the errors above.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
