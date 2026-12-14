from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow
from app.models.enums import ViolationStatus


class Violation(Base):
    __tablename__ = "violations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    timestamp: Mapped[datetime | None] = mapped_column(DateTime, default=utcnow)
    type: Mapped[str | None] = mapped_column(String)  # ViolationType value
    camera_id: Mapped[str | None] = mapped_column(String)
    snapshot_path: Mapped[str | None] = mapped_column(String)
    confidence_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str | None] = mapped_column(String, default=ViolationStatus.PENDING.value)
    details: Mapped[str | None] = mapped_column(String, nullable=True)
