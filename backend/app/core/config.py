"""Typed application settings.

Every value can be overridden with an environment variable prefixed ``UNISHIELD_``
(for example ``UNISHIELD_DATABASE_URL``) or in a ``backend/.env`` file.
All filesystem defaults are absolute, so the server can be started from any directory.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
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

    # --- Storage -----------------------------------------------------------
    database_url: str = _sqlite_url(BACKEND_DIR / "unishield.db")
    media_dir: Path = BACKEND_DIR / "static"
    # Apply pending migrations on startup. Disable in production if migrations run as
    # a separate deployment step (python -m app.db upgrade).
    database_auto_migrate: bool = True
    # Copy a SQLite database file before migrating existing data.
    database_backup_on_migrate: bool = True

    # --- Computer vision ---------------------------------------------------
    model_path: Path = REPO_ROOT / "ml" / "weights" / "unishield-yolov8n.onnx"
    camera_enabled: bool = True
    camera_id: str = "webcam"
    camera_source: str = "0"
    camera_mirror: bool = True
    camera_reconnect_seconds: float = Field(default=5.0, gt=0)
    frame_width: int = Field(default=640, gt=0)
    frame_height: int = Field(default=480, gt=0)
    detection_confidence: float = Field(default=0.4, ge=0.0, le=1.0)
    detection_nms_iou: float = Field(default=0.4, ge=0.0, le=1.0)
    proximity_threshold_px: float = Field(default=150.0, gt=0)
    violation_cooldown_seconds: float = Field(default=60.0, ge=0)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string as well as a JSON list."""
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                import json

                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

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
