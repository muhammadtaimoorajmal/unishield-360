from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import ViolationStatus, ViolationType


class ViolationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    type: ViolationType
    camera_id: str
    snapshot_path: str | None = None
    confidence_score: float | None = None
    status: ViolationStatus
    details: str | None = None
