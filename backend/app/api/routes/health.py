"""Service information and health probes."""

from __future__ import annotations

from typing import Any

from alembic.runtime.migration import MigrationContext
from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text

from app import __version__
from app.core.config import Settings
from app.db.migrate import head_revision
from app.schemas import ApiInfo, ComponentHealth, LivenessResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get("/", response_model=ApiInfo, summary="Service information")
def root(request: Request) -> ApiInfo:
    settings: Settings = request.app.state.settings
    return ApiInfo(
        name=settings.app_name,
        version=__version__,
        environment=settings.environment,
        docs="/docs",
    )


@router.get("/health/live", response_model=LivenessResponse, summary="Liveness probe")
def liveness() -> LivenessResponse:
    """The process is up and able to serve requests."""
    return LivenessResponse(version=__version__)


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    responses={
        503: {
            "model": ReadinessResponse,
            "description": "Database unavailable or schema out of date",
        }
    },
)
def readiness(request: Request, response: Response) -> ReadinessResponse:
    """Check the database, the detection model and the camera pipeline.

    Returns 503 only when the database is unreachable or its schema is out of date
    (migrations not applied); a missing model or camera
    reports ``degraded`` because the academic features keep working without them.
    """
    settings: Settings = request.app.state.settings
    components: dict[str, ComponentHealth] = {}

    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            revision = MigrationContext.configure(connection).get_current_revision()
        expected = head_revision()
        components["database"] = (
            ComponentHealth(status="ok", detail=f"schema {revision}")
            if revision == expected
            else ComponentHealth(
                status="down", detail=f"schema {revision}, expected {expected}: run migrations"
            )
        )
    except Exception as exc:
        components["database"] = ComponentHealth(status="down", detail=type(exc).__name__)

    manager = getattr(request.app.state, "cameras", None)
    pipelines = manager.pipelines() if manager is not None else []
    if pipelines:
        first = pipelines[0]
        components["model"] = (
            ComponentHealth(status="ok", detail=first.model_summary())
            if first.status.model_loaded
            else ComponentHealth(status="down", detail="model not loaded")
        )
        components["camera"] = _camera_health(pipelines)
    else:
        from app.cv.factory import missing_model_files

        missing = missing_model_files(settings)
        components["model"] = (
            ComponentHealth(status="ok", detail="present (not loaded: camera disabled)")
            if not missing
            else ComponentHealth(
                status="down",
                detail="model file missing: " + ", ".join(path.name for path in missing),
            )
        )
        components["camera"] = ComponentHealth(status="disabled")

    if components["database"].status == "down":
        overall = "down"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif any(c.status == "down" for c in components.values()):
        overall = "degraded"
    else:
        overall = "ok"
    return ReadinessResponse(status=overall, version=__version__, components=components)


def _camera_health(pipelines: list[Any]) -> ComponentHealth:
    """``ok`` when every running camera is connected, ``degraded`` when some are."""
    live = [p for p in pipelines if p.status.camera_connected]
    if len(pipelines) == 1:
        only = pipelines[0]
        return (
            ComponentHealth(status="ok", detail=only.camera_summary())
            if live
            else ComponentHealth(status="down", detail=only.status.last_error)
        )
    detail = f"{len(live)} of {len(pipelines)} cameras live"
    if len(live) == len(pipelines):
        return ComponentHealth(status="ok", detail=detail)
    offline = [p.camera_id for p in pipelines if not p.status.camera_connected]
    detail += " (offline: " + ", ".join(offline) + ")"
    return ComponentHealth(status="degraded" if live else "down", detail=detail)
