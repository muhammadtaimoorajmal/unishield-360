"""Site detection policy: the rules every camera applies, edited in the web app."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.db.types import UTCDateTime

#: The only row of ``site_policies``.
SITE_POLICY_ID = 1


class SitePolicy(Base):
    """The detection rules every camera applies (one row, edited by administrators).

    Seeded from the ``UNISHIELD_UNIFORM_*``, ``UNISHIELD_MIXING_*`` and evidence settings
    on first start; see :mod:`app.cv.policy`. Each camera can still switch a rule off
    for itself.
    """

    __tablename__ = "site_policies"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint(
            "uniform_threshold >= -0.2 AND uniform_threshold <= 0.2", name="threshold_range"
        ),
        CheckConstraint(
            "mixing_min_seconds >= 0 AND mixing_min_seconds <= 60", name="min_seconds_range"
        ),
        CheckConstraint("length(uniform_top) >= 2", name="top_not_empty"),
        CheckConstraint("merge_minutes >= 0 AND merge_minutes <= 60", name="merge_range"),
        CheckConstraint("retention_days >= 1 AND retention_days <= 3650", name="retention_range"),
        CheckConstraint(
            "dismissed_retention_days >= 0 AND dismissed_retention_days <= 3650",
            name="dismissed_retention_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=SITE_POLICY_ID)
    uniform_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    #: The men's uniform, in words: ``white shirt`` worn with any of ``uniform_bottoms``.
    uniform_top: Mapped[str] = mapped_column(String(80))
    uniform_bottoms: Mapped[list[str]] = mapped_column(JSON)
    #: How clearly the clothing must match the uniform (see ``Strictness``).
    uniform_threshold: Mapped[float] = mapped_column(Float, default=0.01)
    mixing_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Seconds a man and a woman must stay within the distance before an event.
    mixing_min_seconds: Mapped[float] = mapped_column(Float, default=1.0)
    #: Whether events get a short clip of the seconds around them.
    clips_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    #: Minutes within which an event about the same people counts as a repeat (0: off).
    merge_minutes: Mapped[int] = mapped_column(Integer, default=5)
    #: Days the evidence of pending and confirmed events is kept.
    retention_days: Mapped[int] = mapped_column(Integer, default=90)
    #: Days the evidence of dismissed events is kept after the decision.
    dismissed_retention_days: Mapped[int] = mapped_column(Integer, default=7)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    #: Who last changed it, kept if the account is deleted.
    updated_by_name: Mapped[str | None] = mapped_column(String(120))
