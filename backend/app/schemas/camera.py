from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.cv.zones import MAX_NAME_LENGTH, MAX_POINTS, MAX_ZONES, MIN_POINTS, ZoneKind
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


Fraction = Annotated[float, Field(ge=0, le=1)]


class ZoneSchema(BaseModel):
    """A watch or ignore area, its corners as fractions of the picture (0–1)."""

    name: str = Field(default="", max_length=MAX_NAME_LENGTH, examples=["Footpath"])
    kind: ZoneKind = Field(
        description="watch: only people standing in watch zones are checked; "
        "ignore: people standing here are never checked"
    )
    points: list[tuple[Fraction, Fraction]] = Field(
        min_length=MIN_POINTS,
        max_length=MAX_POINTS,
        description="Corners in drawing order, as (x, y) fractions of the width and height",
        examples=[[[0.1, 0.5], [0.9, 0.5], [0.9, 1.0], [0.1, 1.0]]],
    )

    _strip_name = field_validator("name", mode="before")(_strip)


Zones = Annotated[list[ZoneSchema], Field(max_length=MAX_ZONES)]


class CameraRules(BaseModel):
    """The rules a camera checks, and its site calibration."""

    mixing_enabled: bool = Field(default=True, description="Check gender mixing on this camera")
    uniform_enabled: bool = Field(default=True, description="Check uniform on this camera")
    mixing_distance_m: float = Field(
        default=5.0,
        ge=0.5,
        le=50,
        description="A man and a woman closer than this, in metres, are a mixing event",
    )
    distance_scale: float = Field(
        default=1.0,
        ge=0.25,
        le=4,
        description="Correction for estimated distances: measured ÷ shown "
        "(e.g. 0.8 when a 2 m gap shows as 2.5 m)",
    )
    zones: Zones = Field(default_factory=list)


class CameraBase(CameraRules):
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
    mixing_enabled: bool | None = None
    uniform_enabled: bool | None = None
    mixing_distance_m: float | None = Field(default=None, ge=0.5, le=50)
    distance_scale: float | None = Field(default=None, ge=0.25, le=4)
    zones: Zones | None = None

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
    mixing_enabled: bool
    uniform_enabled: bool
    mixing_distance_m: float
    distance_scale: float
    zones: list[ZoneSchema]
    created_at: datetime
    updated_at: datetime
    live: CameraLive
