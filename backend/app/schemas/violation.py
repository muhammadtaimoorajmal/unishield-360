from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import ViolationStatus, ViolationType


class ViolationBase(BaseModel):
    type: ViolationType
    camera_id: str
    snapshot_path: str
    confidence_score: float
    details: str | None = None


class ViolationRead(ViolationBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    status: ViolationStatus
