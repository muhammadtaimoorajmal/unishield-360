from __future__ import annotations

import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from tests.conftest import textured, write_video
from unishield_ml.dataset import load_data_yaml
from unishield_ml.frames import (
    capture_frames,
    dhash,
    extract_frames,
    hamming,
    safe_stem,
    sharpness,
)
from unishield_ml.splitting import assign_groups, check_dataset, group_key, split_dataset


# --------------------------------------------------------------------------- frames
def test_sharpness_and_hash() -> None:
    sharp = textured(1)
    blurred = cv2.GaussianBlur(sharp, (0, 0), 8)
    assert sharpness(sharp) > 10 * sharpness(blurred)
    assert hamming(dhash(sharp), dhash(sharp.copy())) == 0
    assert hamming(dhash(sharp), dhash(textured(2))) > 10
    assert dhash(cv2.cvtColor(sharp, cv2.COLOR_BGR2GRAY)) == dhash(sharp)


def test_safe_stem() -> None:
    assert safe_stem("Gate cam #1__evening") == "Gate-cam-1-evening"
    assert safe_stem("...") == "clip"


def test_extract_keeps_sharp_distinct_frames(tmp_path: Path) -> None:
    flat = np.full((240, 320, 3), 90, np.uint8)  # featureless: counts as blurry
    frames = [textured(1)] * 10 + [flat] * 5 + [textured(2)] * 5 + [textured(3)] * 5
    video = write_video(tmp_path / "gate cam.avi", frames, fps=10)
    saved, stats = extract_frames(video, tmp_path / "out", every_seconds=0.5)
    # Sampled frames 0, 5, 10, 15, 20: 0 kept, 5 duplicate, 10 blurry, 15 and 20 kept.
    assert stats.considered == 5
    assert stats.kept == 3
    assert stats.duplicates == 1
    assert stats.blurry == 1
    assert [p.name for p in saved] == [
        "gate-cam__000000.jpg",
        "gate-cam__000015.jpg",
        "gate-cam__000020.jpg",
    ]
    limited, _ = extract_frames(video, tmp_path / "limited", every_seconds=0.5, max_frames=1)
    assert len(limited) == 1


def test_extract_rejects_unreadable_video(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        extract_frames(tmp_path / "nope.mp4", tmp_path / "out")


def test_capture_from_a_video_source(tmp_path: Path) -> None:
    video = write_video(tmp_path / "cam.avi", [textured(i) for i in range(12)])
    ticks = iter(range(1000))
    saved = capture_frames(
        str(video),
        tmp_path / "raw",
        every_seconds=2,
        count=3,
        session="lab test",
        clock=lambda: float(next(ticks)),
        sleep=lambda _s: None,
    )
    assert [p.name for p in saved] == [
        "lab-test__000000.jpg",
        "lab-test__000001.jpg",
        "lab-test__000002.jpg",
    ]
    with pytest.raises(ValueError, match="count or a duration"):
        capture_frames(str(video), tmp_path / "raw")
    with pytest.raises(OSError):
        capture_frames(str(tmp_path / "missing.avi"), tmp_path / "raw", count=1)


# --------------------------------------------------------------------------- splitting
def test_group_key() -> None:
    assert group_key(Path("gate-cam__000015.jpg")) == "gate-cam"
    assert group_key(Path("single.jpg")) == "single"


def test_assign_groups_follows_ratios_and_is_deterministic() -> None:
    sizes = {f"clip{i}": 10 for i in range(20)}
    first = assign_groups(sizes, (0.7, 0.15, 0.15), seed=3)
    assert first == assign_groups(sizes, (0.7, 0.15, 0.15), seed=3)
    counts = [sum(1 for v in first.values() if v == i) for i in range(3)]
    assert counts == [14, 3, 3]
    assert (
        assign_groups({"a": 5, "b": 5}, (1, 0, 1))["a"]
        != assign_groups({"a": 5, "b": 5}, (1, 0, 1))["b"]
    )
    with pytest.raises(ValueError):
        assign_groups(sizes, (1, 1))


def _labelled_folder(root: Path, clips: dict[str, int]) -> Path:
    seed = 0
    for clip, frames in clips.items():
        for i in range(frames):
            seed += 1
            cv2.imwrite(str(root / f"{clip}__{i:06d}.jpg"), textured(seed))
            (root / f"{clip}__{i:06d}.txt").write_text("2 0.5 0.5 0.2 0.4\n")
    return root


def test_split_keeps_each_clip_in_one_split(tmp_path: Path) -> None:
    source = tmp_path / "labelled"
    source.mkdir()
    _labelled_folder(source, {f"clip{i}": 4 for i in range(10)})
    (source / "loose.jpg").write_bytes(cv2.imencode(".jpg", textured(99))[1].tobytes())

    summary = split_dataset(source, tmp_path / "ds", seed=1)
    assert sum(summary.images.values()) == 41
    assert summary.single_frame_groups == 1
    assert summary.objects["train"]["female"] > 0
    config = load_data_yaml(tmp_path / "ds" / "data.yaml")
    assert config.names == ("male_compliant", "male_violation", "female")

    report = check_dataset(config)
    assert report.ok, report
    assert sum(report.images.values()) == 41
    assert sum(report.background_images.values()) == 1  # the unlabelled image
    assert (tmp_path / "ds" / "classes.txt").exists()


def test_split_refuses_duplicate_names(tmp_path: Path) -> None:
    source = tmp_path / "src"
    (source / "a").mkdir(parents=True)
    (source / "b").mkdir()
    for folder in ("a", "b"):
        cv2.imwrite(str(source / folder / "same.jpg"), textured(1))
    with pytest.raises(FileExistsError):
        split_dataset(source, tmp_path / "out", ratios=(1, 0, 0))


def test_split_rejects_empty_folder(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no images"):
        split_dataset(tmp_path, tmp_path / "out")


def test_check_finds_leakage_and_label_errors(make_dataset, tmp_path: Path) -> None:
    data = make_dataset(
        {
            "train": {
                "clipA__000001": ["2 0.5 0.5 0.2 0.4"],
                "clipB__000001": ["9 0.5 0.5 0.1 0.1"],
            },
            "test": {"clipA__000002": ["0 0.5 0.5 0.2 0.4"], "other__000001": []},
        }
    )
    root = data.parent
    # The same picture in both splits under different names: a near-duplicate leak.
    shutil.copy(root / "images/train/clipB__000001.jpg", root / "images/test/copy__000001.jpg")
    (root / "labels/test/copy__000001.txt").write_text("")
    (root / "images/test/broken.jpg").write_bytes(b"not an image")

    report = check_dataset(load_data_yaml(data))
    assert not report.ok
    assert report.clips_in_several_splits == {"clipA": ["train", "test"]}
    assert any("out of range" in e for e in report.label_errors)
    assert [p.name for p in report.unreadable_images] == ["broken.jpg"]
    pairs = {(p.first.name, p.second.name) for p in report.cross_split_duplicates}
    assert ("clipB__000001.jpg", "copy__000001.jpg") in pairs
