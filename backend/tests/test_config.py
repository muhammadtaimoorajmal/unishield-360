from __future__ import annotations

import pytest

from app.core.config import BACKEND_DIR, Settings


def test_defaults_are_absolute_and_cwd_independent() -> None:
    settings = Settings(_env_file=None)
    assert settings.media_dir.is_absolute()
    assert settings.model_path.is_absolute()
    assert settings.database_url == f"sqlite:///{(BACKEND_DIR / 'unishield.db').as_posix()}"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://a.test, http://b.test", ["http://a.test", "http://b.test"]),
        ('["http://a.test","http://b.test"]', ["http://a.test", "http://b.test"]),
        ("http://only.test", ["http://only.test"]),
    ],
)
def test_cors_origins_from_environment(monkeypatch, raw: str, expected: list[str]) -> None:
    monkeypatch.setenv("UNISHIELD_CORS_ORIGINS", raw)
    assert Settings(_env_file=None).cors_origins == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("0", 0), ("2", 2), ("rtsp://cam.local/stream", "rtsp://cam.local/stream")],
)
def test_camera_source_value(raw: str, expected: int | str) -> None:
    assert Settings(_env_file=None, camera_source=raw).camera_source_value == expected


def test_environment_variables_override_defaults(monkeypatch) -> None:
    monkeypatch.setenv("UNISHIELD_MIXING_DISTANCE_M", "3.5")
    monkeypatch.setenv("UNISHIELD_CAMERA_ENABLED", "false")
    monkeypatch.setenv("UNISHIELD_UNIFORM_BOTTOMS", "navy trousers, black trousers")
    settings = Settings(_env_file=None)
    assert settings.mixing_distance_m == 3.5
    assert settings.camera_enabled is False
    assert settings.uniform_bottoms == ["navy trousers", "black trousers"]


def test_computer_vision_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.detector == "general"
    assert settings.person_model == "yolox-tiny"
    assert settings.mixing_distance_m == 5.0
    assert settings.uniform_top == "white shirt"
    assert settings.models_dir.is_absolute()


def test_invalid_values_are_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, detection_confidence=1.5)
