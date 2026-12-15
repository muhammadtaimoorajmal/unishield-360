from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from app.cv.taxonomy import DEFAULT_CLASS_NAMES, role_for_name
from unishield_ml.dataset import (
    LabelError,
    YoloBox,
    label_path_for,
    load_data_yaml,
    parse_label_line,
    read_labels,
    to_role_space,
    write_classes_txt,
    write_data_yaml,
    write_labels,
)


def test_parse_label_line() -> None:
    assert parse_label_line("2 0.5 0.5 0.25 0.5") == YoloBox(2, 0.5, 0.5, 0.25, 0.5)


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("1 0.5 0.5 0.2", "expected 5 values"),
        ("x 0.5 0.5 0.2 0.2", "not a number"),
        ("3 0.5 0.5 0.2 0.2", "out of range"),
        ("-1 0.5 0.5 0.2 0.2", "out of range"),
        ("0 1.5 0.5 0.2 0.2", "normalised"),
        ("0 0.5 0.5 0 0.2", "positive"),
    ],
)
def test_parse_label_line_errors(line: str, message: str) -> None:
    with pytest.raises(LabelError, match=message):
        parse_label_line(line, num_classes=3)


def test_box_conversions_round_trip() -> None:
    box = YoloBox.from_xyxy(1, (64, 48, 192, 240), 640, 480)
    assert box.to_xyxy(640, 480) == pytest.approx((64, 48, 192, 240))
    clipped = YoloBox.from_xyxy(0, (-10, -10, 700, 500), 640, 480)
    assert clipped.to_xyxy(640, 480) == pytest.approx((0, 0, 640, 480))


def test_label_files(tmp_path: Path) -> None:
    path = tmp_path / "labels" / "a.txt"
    write_labels(path, [YoloBox(0, 0.5, 0.5, 0.1, 0.2), YoloBox(2, 0.25, 0.25, 0.1, 0.1)])
    assert [b.class_id for b in read_labels(path, 3)] == [0, 2]
    write_labels(path, [])
    assert path.read_text() == ""
    assert read_labels(tmp_path / "missing.txt") == []  # background image
    path.write_text("0 0.5 0.5 0.1 0.2\n\n9 0.5 0.5 0.1 0.1\n")
    with pytest.raises(LabelError, match=r"a\.txt:3"):
        read_labels(path, 3)


def test_label_path_for() -> None:
    image = Path("data/images/test/clip__000001.jpg")
    assert label_path_for(image) == Path("data/labels/test/clip__000001.txt")
    assert label_path_for(Path("flat/a.png")) == Path("flat/a.txt")


def test_load_data_yaml_with_mapping_and_list(tmp_path: Path) -> None:
    (tmp_path / "images" / "test").mkdir(parents=True)
    (tmp_path / "data.yaml").write_text(
        "path: .\ntest: images/test\nnames:\n  0: Female\n  1: Male_Violation\n"
    )
    config = load_data_yaml(tmp_path / "data.yaml")
    assert config.names == ("Female", "Male_Violation")
    assert config.splits == {"test": tmp_path / "images" / "test"}
    assert [r.value for r in config.roles()] == ["female", "male_violation"]
    with pytest.raises(KeyError):
        config.images("train")

    (tmp_path / "list.yaml").write_text("test: images/test\nnames: [a, b]\n")
    assert load_data_yaml(tmp_path / "list.yaml").names == ("a", "b")
    (tmp_path / "bad.yaml").write_text("names: 3\n")
    with pytest.raises(ValueError, match="names"):
        load_data_yaml(tmp_path / "bad.yaml")


def test_data_yaml_from_image_list_file(tmp_path: Path) -> None:
    (tmp_path / "test.txt").write_text("images/a.jpg\n\nimages/b.jpg\n")
    (tmp_path / "data.yaml").write_text("test: test.txt\nnames: [female]\n")
    images = load_data_yaml(tmp_path / "data.yaml").images("test")
    assert [p.name for p in images] == ["a.jpg", "b.jpg"]


def test_write_data_yaml_and_classes(tmp_path: Path) -> None:
    (tmp_path / "images" / "train").mkdir(parents=True)
    (tmp_path / "images" / "test").mkdir(parents=True)
    config = load_data_yaml(write_data_yaml(tmp_path))
    assert config.names == ("male_compliant", "male_violation", "female")
    assert set(config.splits) == {"train", "test"}
    assert write_classes_txt(tmp_path).read_text().split() == list(config.names)


def test_to_role_space_maps_the_shipped_model_classes() -> None:
    roles = [role_for_name(n) for n in DEFAULT_CLASS_NAMES]
    mapped, keep = to_role_space(np.array([4, 5, 6, 0, 3]), roles)
    assert keep.tolist() == [True, True, True, False, False]
    assert mapped[keep].tolist() == [0, 1, 2]
    empty, keep_empty = to_role_space(np.zeros(0), roles)
    assert empty.size == 0 and keep_empty.size == 0
