"""The site's detection policy and the uniform preview."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.cv.policy import MAX_BOTTOMS, MAX_WORDING, MIN_WORDING, Strictness, clean_wording

#: Plain English words: the recogniser reads the uniform description in English.
WORDING_PATTERN = r"^\s*[A-Za-z][A-Za-z '\-]*\s*$"

Wording = Annotated[
    str,
    Field(min_length=MIN_WORDING, max_length=MAX_WORDING, pattern=WORDING_PATTERN),
    AfterValidator(clean_wording),
]
Bottoms = Annotated[list[Wording], Field(min_length=1, max_length=MAX_BOTTOMS)]
Threshold = Annotated[float, Field(ge=-0.2, le=0.2)]
NamedStrictness = Literal["relaxed", "balanced", "strict"]


def _unique(values: list[str] | None) -> list[str] | None:
    if values is not None and len(set(values)) != len(values):
        raise ValueError("list each trouser description once")
    return values


class UniformWording(BaseModel):
    """A uniform description, with how strictly it is judged."""

    uniform_top: Wording | None = Field(
        default=None, description="What men wear on top", examples=["white shirt"]
    )
    uniform_bottoms: Bottoms | None = Field(
        default=None,
        description="Trousers allowed with it (any one of them)",
        examples=[["black trousers", "grey trousers"]],
    )
    uniform_strictness: NamedStrictness | None = Field(
        default=None,
        description="relaxed flags fewer men, strict more; balanced is the calibrated default",
    )
    uniform_threshold: Threshold | None = Field(
        default=None,
        description="Advanced: the exact margin a man's clothing needs to count as the "
        "uniform. Use either this or uniform_strictness.",
    )

    _unique_bottoms = field_validator("uniform_bottoms")(_unique)

    @model_validator(mode="after")
    def _one_strictness(self) -> UniformWording:
        if self.uniform_strictness is not None and self.uniform_threshold is not None:
            raise ValueError("give uniform_strictness or uniform_threshold, not both")
        return self


class PolicyUpdate(UniformWording):
    """Only the fields given change."""

    uniform_enabled: bool | None = Field(default=None, description="Check uniform on every camera")
    mixing_enabled: bool | None = Field(
        default=None, description="Check gender mixing on every camera"
    )
    mixing_min_seconds: float | None = Field(
        default=None,
        ge=0,
        le=60,
        description="Seconds a man and a woman must stay within the distance before an event",
    )
    clips_enabled: bool | None = Field(
        default=None, description="Save a short clip of the seconds around each event"
    )
    merge_minutes: int | None = Field(
        default=None,
        ge=0,
        le=60,
        description="Minutes within which an event about the same people counts as a "
        "repeat of the earlier one; 0 records every event separately",
    )
    retention_days: int | None = Field(
        default=None,
        ge=1,
        le=3650,
        description="Days the evidence of pending and confirmed events is kept",
    )
    dismissed_retention_days: int | None = Field(
        default=None,
        ge=0,
        le=3650,
        description="Days the evidence of a dismissed event is kept after the decision",
    )


class PreviewRequest(UniformWording):
    """Judge a camera's newest picture by this wording (the saved one where omitted)."""

    camera_id: int = Field(gt=0)


class EvidenceStatus(BaseModel):
    """Disk space taken by evidence, and the latest retention clean-up."""

    files: int
    bytes: int
    #: Space left on the disk that holds the evidence.
    free_bytes: int | None
    total_bytes: int | None
    #: Whether this server can write clips (its video encoder supports WebM).
    clips_available: bool
    #: Whether clips are paused because the disk is nearly full (snapshots go on).
    clips_paused: bool = False
    last_cleanup_at: datetime | None = None
    #: Events whose evidence the latest clean-up deleted.
    last_cleanup_events: int = 0
    last_cleanup_files: int = 0


class PolicyRead(BaseModel):
    uniform_enabled: bool
    uniform_top: str
    uniform_bottoms: list[str]
    uniform_strictness: Strictness
    uniform_threshold: float
    #: How events put it, e.g. ``white shirt with black or grey trousers``.
    uniform_description: str
    mixing_enabled: bool
    mixing_min_seconds: float
    clips_enabled: bool
    merge_minutes: int
    retention_days: int
    dismissed_retention_days: int
    evidence: EvidenceStatus
    #: Whether new wording can be used (the optional text encoder is installed).
    rewording_available: bool
    #: The built-in uniform wording, which always works.
    default_top: str
    default_bottoms: list[str]
    updated_at: datetime | None
    updated_by_name: str | None


class PreviewPersonRead(BaseModel):
    track: int
    box: tuple[float, float, float, float] = Field(
        description="x1, y1, x2, y2 as fractions of the picture's width and height"
    )
    gender: Literal["man", "woman", "unsure"]
    uniform: Literal["uniform", "no_uniform", "not_judged"] | None = Field(
        description="For men only; not_judged when too far away or cut off by the frame"
    )
    margin: float | None


class PreviewRead(BaseModel):
    camera_id: int
    #: The picture the people were judged on, as a ``data:image/jpeg;base64,`` URL.
    image: str
    width: int
    height: int
    uniform_description: str
    uniform_threshold: float
    people: list[PreviewPersonRead]
