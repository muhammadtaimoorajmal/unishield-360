from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class MessageResponse(BaseModel):
    message: str


class StatusResponse(BaseModel):
    status: str
    message: str | None = None


class ApiInfo(BaseModel):
    name: str
    version: str
    environment: str
    docs: str


class ComponentHealth(BaseModel):
    status: Literal["ok", "degraded", "down", "disabled"]
    detail: str | None = None


class LivenessResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


class ReadinessResponse(BaseModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    components: dict[str, ComponentHealth]
