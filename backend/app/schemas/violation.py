from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models.enums import ViolationStatus, ViolationType

MEDIA_URL_PREFIX = "/api/v1/media/"
_LEGACY_PREFIX = "/static/"


def media_url(path: str | None) -> str | None:
    """Public URL of a stored media file (relative to the media directory)."""
    if not path:
        return None
    if path.startswith(_LEGACY_PREFIX):
        path = path[len(_LEGACY_PREFIX) :]
    return MEDIA_URL_PREFIX + path.lstrip("/")


class EventPerson(BaseModel):
    """One person involved in an event."""

    role: Literal["man", "woman"]
    #: The person's track number on the camera (as shown on the live video).
    track: int
    #: Location of the person's close-up inside the media directory.
    crop: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def crop_url(self) -> str | None:
        """Where the close-up can be fetched (requires a monitoring role)."""
        return media_url(self.crop)


class EventFacts(BaseModel):
    """What happened, as data, so the web app can describe it in the reader's language."""

    model_config = ConfigDict(extra="ignore")

    rule: Literal["mixing", "uniform"]
    #: Estimated distance between the man and the woman (mixing), in metres.
    distance_m: float | None = None
    #: How long they stayed that close when the event was raised (mixing), in seconds.
    seconds: float | None = None
    #: Whether the two were walking together (both moved the same way) (mixing).
    together: bool | None = None
    people: list[EventPerson] = Field(default_factory=list)


class ViolationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    type: ViolationType
    camera_id: str
    #: Location of the evidence image inside the media directory.
    snapshot_path: str | None = None
    confidence_score: float | None = None
    status: ViolationStatus
    details: str | None = None
    facts: EventFacts | None = None
    reviewed_by_id: int | None = None
    reviewed_at: datetime | None = None
    #: Location of the short video of the seconds around the event.
    clip_path: str | None = None
    #: How many times the same people raised it (repeats are merged into one event).
    occurrences: int = 1
    #: When it was last seen again (``None`` while it happened once).
    last_seen_at: datetime | None = None
    #: When the retention policy deleted its snapshot, close-ups and clip.
    evidence_deleted_at: datetime | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def snapshot_url(self) -> str | None:
        """Where the evidence image can be fetched (requires a monitoring role)."""
        return media_url(self.snapshot_path)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def clip_url(self) -> str | None:
        """Where the event's clip (WebM video) can be fetched (requires a monitoring role)."""
        return media_url(self.clip_path)


class ViolationSummary(BaseModel):
    """Event counts since a point in time, plus everything still awaiting review."""

    since: datetime
    #: Events awaiting review, whenever they happened.
    pending: int
    #: Events since ``since``.
    total: int
    by_type: dict[ViolationType, int]
    by_status: dict[ViolationStatus, int]
