"""Typed application settings.

Every value can be overridden with an environment variable prefixed ``UNISHIELD_``
(for example ``UNISHIELD_DATABASE_URL``) or in a ``backend/.env`` file.
All filesystem defaults are absolute, so the server can be started from any directory.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="UNISHIELD_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application -------------------------------------------------------
    app_name: str = "UniShield 360 API"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False

    # --- Logging -----------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False

    # --- HTTP --------------------------------------------------------------
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # --- Authentication ----------------------------------------------------
    # Signs access tokens. Required in production (at least 32 characters); in
    # development a random key is generated at startup, so sessions end on restart.
    secret_key: SecretStr | None = None
    access_token_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_days: int = Field(default=7, ge=1, le=90)
    # Secure (HTTPS-only) cookies; defaults to on in production.
    cookie_secure: bool | None = None
    login_max_attempts: int = Field(default=5, ge=1)
    login_window_seconds: int = Field(default=900, ge=1)

    # --- Storage -----------------------------------------------------------
    database_url: str = _sqlite_url(BACKEND_DIR / "unishield.db")
    media_dir: Path = BACKEND_DIR / "static"
    # Apply pending migrations on startup. Disable in production if migrations run as
    # a separate deployment step (python -m app.db upgrade).
    database_auto_migrate: bool = True
    # Copy a SQLite database file before migrating existing data.
    database_backup_on_migrate: bool = True

    # --- Computer vision ---------------------------------------------------
    camera_enabled: bool = True
    camera_id: str = "webcam"
    camera_source: str = "0"
    camera_mirror: bool = True
    camera_reconnect_seconds: float = Field(default=5.0, gt=0)
    # Processing size: frames are scaled to fit inside it, keeping their shape.
    frame_width: int = Field(default=640, gt=0)
    frame_height: int = Field(default=480, gt=0)
    # Horizontal field of view of the camera lens, used to estimate distances in
    # metres (70 degrees suits most webcams and CCTV cameras).
    camera_hfov_deg: float = Field(default=70.0, ge=10.0, le=170.0)

    # Detector: "general" finds people with a pretrained person detector and
    # recognises gender and uniform per person (works on any footage); "custom" uses
    # a model trained on the policy classes (UNISHIELD_MODEL_PATH).
    detector: Literal["general", "custom"] = "general"
    # Folder of the downloaded models (python scripts/download_models.py).
    models_dir: Path = REPO_ROOT / "models"
    person_model: Literal["yolox-nano", "yolox-tiny", "yolox-s"] = "yolox-tiny"
    person_confidence: float = Field(default=0.5, ge=0.05, le=0.95)
    model_path: Path = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"
    # Inference engine: auto picks the fastest that works here (OpenVINO on an Intel
    # GPU/NPU when installed, then ONNX Runtime, then OpenCV). See app/cv/inference.py.
    inference_engine: Literal["auto", "onnxruntime", "openvino", "opencv"] = "auto"
    inference_device: Literal["auto", "cpu", "gpu", "npu", "cuda", "directml", "coreml"] = "auto"
    # CPU threads for inference; 0 lets the engine decide.
    inference_threads: int = Field(default=0, ge=0, le=256)
    # GPU precision for OpenVINO: f32 matches the trained model exactly, f16 is faster.
    inference_precision: Literal["auto", "f32", "f16"] = "auto"
    # JPEG quality of the live stream (lower = less bandwidth per viewer).
    stream_jpeg_quality: int = Field(default=80, ge=30, le=100)
    # Custom model only: score threshold, NMS overlap and upward box extension.
    detection_confidence: float = Field(default=0.4, ge=0.0, le=1.0)
    detection_nms_iou: float = Field(default=0.4, ge=0.0, le=1.0)
    detection_head_expansion: float = Field(default=0.45, ge=0.0, le=1.0)

    # Person recognition (general detector): gender and uniform per tracked person.
    recognition_enabled: bool = True
    recognition_device: Literal["auto", "cpu", "gpu", "npu"] = "auto"
    # People looked at per frame; more decides faster but costs more compute.
    recognitions_per_frame: int = Field(default=2, ge=1, le=16)

    # Uniform policy (men only), described in words.
    uniform_enabled: bool = True
    uniform_top: str = Field(default="white shirt", min_length=2, max_length=80)
    uniform_bottoms: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["black trousers", "grey trousers", "dark grey trousers"]
    )
    uniform_threshold: float = Field(default=0.01, ge=-0.2, le=0.2)

    # Gender-mixing policy: a man and a woman within this distance for this long.
    mixing_enabled: bool = True
    mixing_distance_m: float = Field(default=5.0, gt=0, le=50)
    mixing_min_seconds: float = Field(default=1.0, ge=0, le=60)
    # Average body height used as the scale for distance estimates.
    person_height_m: float = Field(default=1.7, ge=1.0, le=2.2)

    violation_cooldown_seconds: float = Field(default=60.0, ge=0)

    # Evidence. The four settings below only seed the site policy on first start;
    # afterwards they are edited on the Detection rules page.
    evidence_clips: bool = True
    event_merge_minutes: int = Field(default=5, ge=0, le=60)
    evidence_retention_days: int = Field(default=90, ge=1, le=3650)
    dismissed_retention_days: int = Field(default=7, ge=0, le=3650)
    # Seconds of video kept before and after an event in its clip.
    clip_pre_seconds: float = Field(default=3.0, ge=0, le=15)
    clip_post_seconds: float = Field(default=4.0, ge=0, le=15)
    # Clips pause when less disk space than this is left for evidence (snapshots go on).
    evidence_min_free_mb: int = Field(default=1024, ge=0)
    # Minutes between two runs of the retention clean-up.
    evidence_sweep_minutes: int = Field(default=60, ge=1, le=1440)

    @field_validator("cors_origins", "uniform_bottoms", mode="before")
    @classmethod
    def _split_lists(cls, value: object) -> object:
        """Accept a comma-separated string as well as a JSON list."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _require_secret_in_production(self) -> Self:
        if self.environment == "production":
            secret = self.secret_key.get_secret_value() if self.secret_key else ""
            if len(secret) < 32:
                raise ValueError(
                    "UNISHIELD_SECRET_KEY must be set to at least 32 characters in production"
                )
        return self

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment == "production"

    @property
    def camera_source_value(self) -> int | str:
        """Camera index (``"0"`` → ``0``) or a stream URL / file path."""
        return int(self.camera_source) if self.camera_source.isdigit() else self.camera_source

    @property
    def violations_dir(self) -> Path:
        return self.media_dir / "violations"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    """Process-wide settings singleton (overridden in tests)."""
    return Settings()
