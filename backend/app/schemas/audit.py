from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.audit import AuditAction


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    action: AuditAction
    actor_id: int | None = None
    actor_name: str | None = None
    target_id: int | None = None
    target_name: str | None = None
    details: dict[str, Any] | None = None
    ip_address: str | None = None
