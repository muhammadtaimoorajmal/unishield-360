from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.cameras import KEY_PATTERN

CameraState = Literal["live", "connecting", "offline", "stopped", "disabled"]


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _check_key(value: str | None) -> str | None:
    if value is not None and not KEY_PATTERN.match(value):
        raise ValueError(
            "use 1-64 lowercase letters, digits and hyphens, starting and ending with a "
            "letter or digit"
        )
    return value


class CameraBase(BaseModel):
    name: str = Field(min_length=1, max_length=120, examples=["Main gate"])
    location: str | None = Field(default=None, max_length=120, examples=["North entrance"])
    source: str = Field(
        min_length=1,
        max_length=1024,
        description="Webcam index (0, 1, …), stream URL (rtsp://…, http://…) or video file path",
        examples=["rtsp://viewer:password@192.168.1.50:554/stream1"],
    )
    enabled: bool = True
    mirror: bool = Field(default=False, description="Flip the picture horizontally")
    hfov_deg: float = Field(
        default=70.0,
        ge=10,
        le=170,
        description="Horizontal field of view of the lens, in degrees (from its data sheet)",
    )

    _strip_text = field_validator("name", "location", "source", mode="before")(_strip)


class CameraCreate(CameraBase):
    key: str | None = Field(
        default=None,
        max_length=64,
        description="Short stable name recorded on events; made from the name when omitted",
        examples=["main-gate"],
    )

    _key = field_validator("key")(_check_key)


class CameraUpdate(BaseModel):
    """Partial update. A source that still shows the masked password keeps the stored one."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    source: str | None = Field(default=None, min_length=1, max_length=1024)
    enabled: bool | None = None
    mirror: bool | None = None
    hfov_deg: float | None = Field(default=None, ge=10, le=170)

    _strip_text = field_validator("name", "location", "source", mode="before")(_strip)


class CameraLive(BaseModel):
    """What the camera's worker is doing right now."""

    state: CameraState = Field(
        description="live: delivering frames; connecting: starting or reconnecting; "
        "offline: cannot reach the camera; stopped: enabled but not running; "
        "disabled: switched off (or video processing is off on this server)"
    )
    fps: float = 0.0
    latency_ms: float = 0.0
    people: int = 0
    error: str | None = None


class CameraRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    name: str
    location: str | None
    kind: Literal["webcam", "stream", "file"]
    source: str = Field(description="The source, with any password masked")
    enabled: bool
    mirror: bool
    hfov_deg: float
    created_at: datetime
    updated_at: datetime
    live: CameraLive
