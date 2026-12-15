from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field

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
    reviewed_by_id: int | None = None
    reviewed_at: datetime | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def snapshot_url(self) -> str | None:
        """Where the evidence image can be fetched (requires a monitoring role)."""
        return media_url(self.snapshot_path)


class ViolationSummary(BaseModel):
    """Event counts since a point in time, plus everything still awaiting review."""

    since: datetime
    #: Events awaiting review, whenever they happened.
    pending: int
    #: Events since ``since``.
    total: int
    by_type: dict[ViolationType, int]
    by_status: dict[ViolationStatus, int]
