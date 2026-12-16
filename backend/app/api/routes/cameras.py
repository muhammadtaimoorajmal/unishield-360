"""Camera registry: list, add, edit and remove cameras, and watch each one live."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ADMINS, MONITORING, client_ip, require_roles
from app.api.routes.stream import live_status, mjpeg_response
from app.cv.manager import CameraConfig
from app.db import get_db
from app.models import AuditAction, Camera, User
from app.schemas import CameraCreate, CameraLive, CameraRead, CameraUpdate, LiveVideoStatus
from app.services import audit
from app.services.cameras import (
    default_mixing_distance,
    mask_source,
    slugify,
    source_kind,
    unmask_source,
)

router = APIRouter(prefix="/api/v1/cameras", tags=["Cameras"])
logger = logging.getLogger("unishield.cameras")

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]
AdminUser = Annotated[User, Depends(require_roles(*ADMINS))]

REQUIRED_FIELDS = (
    "name",
    "source",
    "enabled",
    "mirror",
    "hfov_deg",
    "mixing_enabled",
    "uniform_enabled",
    "mixing_distance_m",
    "distance_scale",
    "zones",
)


def _manager(request: Request) -> Any:
    return getattr(request.app.state, "cameras", None)


def _read(camera: Camera, manager: Any) -> CameraRead:
    live = manager.live(CameraConfig.of(camera)) if manager is not None else {"state": "disabled"}
    return CameraRead(
        id=camera.id,
        key=camera.key,
        name=camera.name,
        location=camera.location,
        kind=source_kind(camera.source),
        source=mask_source(camera.source),
        enabled=camera.enabled,
        mirror=camera.mirror,
        hfov_deg=camera.hfov_deg,
        mixing_enabled=camera.mixing_enabled,
        uniform_enabled=camera.uniform_enabled,
        mixing_distance_m=camera.mixing_distance_m,
        distance_scale=camera.distance_scale,
        zones=camera.zones or [],
        created_at=camera.created_at,
        updated_at=camera.updated_at,
        live=CameraLive(**live),
    )


def _get_or_404(db: Session, camera_id: int) -> Camera:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    return camera


def _free_key(db: Session, wanted: str) -> str:
    """``wanted``, or ``wanted-2``, ``wanted-3``… if a camera already uses it."""
    taken = set(db.scalars(select(Camera.key).where(Camera.key.like(f"{wanted}%"))))
    if wanted not in taken:
        return wanted
    n = 2
    while f"{wanted[:60]}-{n}" in taken:
        n += 1
    return f"{wanted[:60]}-{n}"


def _audit_value(field: str, value: Any) -> Any:
    """A camera setting as the access log shows it: no password, zones as a count."""
    if field == "source":
        return mask_source(value)
    if field == "zones":
        return len(value or [])
    return value


def _apply(request: Request, camera: Camera) -> None:
    manager = _manager(request)
    if manager is None:
        return
    try:
        manager.apply(CameraConfig.of(camera))
    except Exception:  # the camera is saved; its worker reports the problem in its state
        logger.exception("Camera %s could not be started", camera.key)


@router.get("", response_model=list[CameraRead], summary="List cameras with their live state")
def list_cameras(request: Request, _: MonitoringUser, db: Session = Depends(get_db)) -> Any:
    manager = _manager(request)
    cameras = db.scalars(select(Camera).order_by(Camera.id)).all()
    return [_read(camera, manager) for camera in cameras]


@router.post("", response_model=CameraRead, status_code=201, summary="Add a camera")
def create_camera(
    payload: CameraCreate, request: Request, admin: AdminUser, db: Session = Depends(get_db)
) -> Any:
    if payload.key is not None:
        if db.scalar(select(Camera.id).where(Camera.key == payload.key)) is not None:
            raise HTTPException(status_code=409, detail="A camera with this key already exists")
        key = payload.key
    else:
        key = _free_key(db, slugify(payload.name))
    data = payload.model_dump(exclude={"key"}, mode="json")
    if "mixing_distance_m" not in payload.model_fields_set:
        data["mixing_distance_m"] = default_mixing_distance(request.app.state.settings)
    camera = Camera(key=key, **data)
    db.add(camera)
    db.flush()
    audit.record(
        db,
        AuditAction.CAMERA_CREATED,
        actor=admin,
        details={
            "camera": camera.key,
            "name": camera.name,
            "kind": source_kind(camera.source),
            "source": mask_source(camera.source),
            "zones": len(camera.zones),
        },
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(camera)
    logger.info("User %s added camera %s", admin.id, camera.key)
    _apply(request, camera)
    return _read(camera, _manager(request))


@router.get("/{camera_id}", response_model=CameraRead, summary="Get one camera")
def get_camera(
    camera_id: int, request: Request, _: MonitoringUser, db: Session = Depends(get_db)
) -> Any:
    return _read(_get_or_404(db, camera_id), _manager(request))


@router.patch("/{camera_id}", response_model=CameraRead, summary="Edit a camera")
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    request: Request,
    admin: AdminUser,
    db: Session = Depends(get_db),
) -> Any:
    camera = _get_or_404(db, camera_id)
    data = payload.model_dump(exclude_unset=True, mode="json")
    for field in REQUIRED_FIELDS:  # null means "leave as it is" for required fields
        if data.get(field) is None:
            data.pop(field, None)
    if "source" in data:
        data["source"] = unmask_source(data["source"], camera.source)
    before = {field: getattr(camera, field) for field in data}
    for field, value in data.items():
        setattr(camera, field, value)
    changed = {
        field: [_audit_value(field, before[field]), _audit_value(field, value)]
        for field, value in data.items()
        if before[field] != value
    }
    if changed:
        audit.record(
            db,
            AuditAction.CAMERA_UPDATED,
            actor=admin,
            details={"camera": camera.key, "changes": changed},
            ip_address=client_ip(request),
        )
    db.commit()
    db.refresh(camera)
    if changed:
        logger.info("User %s edited camera %s: %s", admin.id, camera.key, sorted(changed))
    _apply(request, camera)
    return _read(camera, _manager(request))


@router.delete("/{camera_id}", status_code=204, summary="Remove a camera")
def delete_camera(
    camera_id: int, request: Request, admin: AdminUser, db: Session = Depends(get_db)
) -> Response:
    camera = _get_or_404(db, camera_id)
    manager = _manager(request)
    if manager is not None:
        manager.remove(camera.id)
    audit.record(
        db,
        AuditAction.CAMERA_DELETED,
        actor=admin,
        details={"camera": camera.key, "name": camera.name},
        ip_address=client_ip(request),
    )
    db.delete(camera)
    db.commit()
    logger.info("User %s removed camera %s", admin.id, camera.key)
    return Response(status_code=204)


@router.get(
    "/{camera_id}/stream",
    summary="Live annotated video of one camera (MJPEG)",
    response_class=StreamingResponse,
    responses={503: {"description": "The camera is not running"}},
)
def camera_stream(
    camera_id: int, request: Request, _: MonitoringUser, db: Session = Depends(get_db)
) -> StreamingResponse:
    _get_or_404(db, camera_id)
    manager = _manager(request)
    pipeline = manager.get(camera_id) if manager is not None else None
    if pipeline is None or not pipeline.running:
        raise HTTPException(status_code=503, detail="Camera is not running")
    return mjpeg_response(pipeline)


@router.get(
    "/{camera_id}/status",
    response_model=LiveVideoStatus,
    summary="Live performance of one camera",
)
def camera_status(
    camera_id: int, request: Request, _: MonitoringUser, db: Session = Depends(get_db)
) -> LiveVideoStatus:
    camera = _get_or_404(db, camera_id)
    manager = _manager(request)
    pipeline = manager.get(camera_id) if manager is not None else None
    enabled = bool(manager is not None and manager.enabled and camera.enabled)
    return live_status(pipeline, enabled=enabled, camera_id=camera.key)


@router.get(
    "/{camera_id}/snapshot",
    summary="Current picture of one camera, without overlays (JPEG)",
    response_class=Response,
    responses={
        200: {"content": {"image/jpeg": {}}, "description": "The newest camera picture"},
        503: {"description": "The camera is not running or has no picture yet"},
    },
)
def camera_snapshot(
    camera_id: int, request: Request, _: MonitoringUser, db: Session = Depends(get_db)
) -> Response:
    """The picture zones are drawn on: mirrored and resized like the analysed video,
    so a zone's corners match what the rules see."""
    _get_or_404(db, camera_id)
    manager = _manager(request)
    pipeline = manager.get(camera_id) if manager is not None else None
    jpeg = pipeline.still_jpeg() if pipeline is not None and pipeline.running else None
    if jpeg is None:
        raise HTTPException(status_code=503, detail="Camera is not running")
    return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
