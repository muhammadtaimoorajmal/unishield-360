from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, CheckConstraint, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime, enum_column
from app.models.enums import ViolationStatus, ViolationType


class Violation(Base):
    """A policy event flagged by the computer-vision pipeline, awaiting human review."""

    __tablename__ = "violations"
    __table_args__ = (
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name="confidence_range",
        ),
        CheckConstraint("occurrences >= 1", name="occurrences_positive"),
        Index(None, "status", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    type: Mapped[ViolationType] = mapped_column(enum_column(ViolationType, "type"))
    camera_id: Mapped[str] = mapped_column(String(64))
    snapshot_path: Mapped[str | None] = mapped_column(String(255))
    confidence_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[ViolationStatus] = mapped_column(
        enum_column(ViolationStatus, "status"), default=ViolationStatus.PENDING
    )
    details: Mapped[str | None] = mapped_column(String)
    #: What happened, as data (rule, distance, seconds, the people involved and their
    #: close-ups), so the web app can describe the event in the reader's language.
    #: ``details`` keeps an English sentence for logs and older clients.
    facts: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    #: Short video of the seconds around the event, inside the media directory.
    clip_path: Mapped[str | None] = mapped_column(String(255))
    #: How many times the same people raised this event (repeats are merged into it).
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    #: When it was last seen again; ``None`` while it happened only once.
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    #: When the retention policy deleted its snapshot, close-ups and clip.
    evidence_deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Who last reviewed the event, and when (audit trail).
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
