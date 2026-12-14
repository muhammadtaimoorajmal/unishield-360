"""Service information and health probes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text

from app import __version__
from app.core.config import Settings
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
    responses={503: {"model": ReadinessResponse, "description": "Database unavailable"}},
)
def readiness(request: Request, response: Response) -> ReadinessResponse:
    """Check the database, the detection model and the camera pipeline.

    Returns 503 only when the database is unreachable; a missing model or camera
    reports ``degraded`` because the academic features keep working without them.
    """
    settings: Settings = request.app.state.settings
    components: dict[str, ComponentHealth] = {}

    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        components["database"] = ComponentHealth(status="ok")
    except Exception as exc:
        components["database"] = ComponentHealth(status="down", detail=type(exc).__name__)

    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        pipeline_status = pipeline.status
        components["model"] = (
            ComponentHealth(status="ok")
            if pipeline_status.model_loaded
            else ComponentHealth(status="down", detail="model not loaded")
        )
        components["camera"] = (
            ComponentHealth(status="ok", detail=f"{pipeline_status.fps:.1f} fps")
            if pipeline_status.camera_connected
            else ComponentHealth(status="down", detail=pipeline_status.last_error)
        )
    else:
        components["model"] = (
            ComponentHealth(status="ok", detail="present (not loaded: camera disabled)")
            if settings.model_path.exists()
            else ComponentHealth(status="down", detail="model file missing")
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
