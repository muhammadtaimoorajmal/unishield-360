"""Aggregates every route module into a single router."""

from fastapi import APIRouter

from app.api.routes import (
    attendance,
    auth,
    cameras,
    health,
    media,
    policy,
    stream,
    users,
    violations,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(users.audit_router)
api_router.include_router(violations.router)
api_router.include_router(attendance.router)
api_router.include_router(attendance.legacy_router)
api_router.include_router(stream.router)
api_router.include_router(cameras.router)
api_router.include_router(policy.router)
api_router.include_router(media.router)
