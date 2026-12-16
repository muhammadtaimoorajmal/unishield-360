"""The site's detection policy: the men's uniform in words, its strictness, the
site-wide rule switches and how evidence is kept, with a preview of the uniform on a
live camera."""

from __future__ import annotations

import base64
import logging
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import ADMINS, MONITORING, client_ip, require_roles
from app.core.config import Settings
from app.cv.catalog import SIGLIP_TEXT, SIGLIP_TOKENIZER
from app.cv.clips import clip_encoder_available
from app.cv.policy import (
    STRICTNESS_THRESHOLDS,
    PolicyConfig,
    Strictness,
    describe_changes,
    wording_problem,
)
from app.cv.recognition import (
    DEFAULT_UNIFORM_BOTTOMS,
    DEFAULT_UNIFORM_TOP,
    PROMPT_BANK_PATH,
    PromptBank,
    RecognitionError,
)
from app.db import get_db
from app.models import AuditAction, Camera, SitePolicy, User
from app.schemas.policy import (
    EvidenceStatus,
    PolicyRead,
    PolicyUpdate,
    PreviewPersonRead,
    PreviewRead,
    PreviewRequest,
    UniformWording,
)
from app.services import audit
from app.services.evidence import storage_usage
from app.services.policy import load_policy, store_policy

router = APIRouter(prefix="/api/v1/policy", tags=["Policy"])
logger = logging.getLogger("unishield.policy")

#: Policy fields given as they are (no wording rules apply).
SWITCHES = frozenset(
    {
        "uniform_enabled",
        "mixing_enabled",
        "mixing_min_seconds",
        "clips_enabled",
        "merge_minutes",
        "retention_days",
        "dismissed_retention_days",
    }
)
RETENTION = frozenset({"retention_days", "dismissed_retention_days"})

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]
AdminUser = Annotated[User, Depends(require_roles(*ADMINS))]


@lru_cache(maxsize=1)
def _shipped_bank(path: Path = PROMPT_BANK_PATH) -> PromptBank:
    """The prompt bank that ships with the backend (text embeddings, no encoder)."""
    return PromptBank.load(path)


def rewording_available(settings: Settings) -> bool:
    """Whether the optional SigLIP text encoder is installed (needed for new wording)."""
    models = settings.models_dir
    return (models / SIGLIP_TEXT).exists() and (models / SIGLIP_TOKENIZER).exists()


def _manager(request: Request) -> Any:
    return getattr(request.app.state, "cameras", None)


def _evidence(request: Request) -> EvidenceStatus:
    settings: Settings = request.app.state.settings
    usage = storage_usage(settings.violations_dir)
    janitor = getattr(request.app.state, "evidence", None)
    last = janitor.last if janitor is not None else None
    return EvidenceStatus(
        files=usage.files,
        bytes=usage.bytes,
        free_bytes=usage.free_bytes,
        total_bytes=usage.total_bytes,
        clips_available=clip_encoder_available(),
        clips_paused=usage.free_bytes is not None
        and usage.free_bytes < settings.evidence_min_free_mb * 1024**2,
        last_cleanup_at=last.at if last is not None else None,
        last_cleanup_events=last.events if last is not None else 0,
        last_cleanup_files=last.files if last is not None else 0,
    )


def _read(row: SitePolicy, request: Request) -> PolicyRead:
    settings: Settings = request.app.state.settings
    policy = PolicyConfig.of(row)
    return PolicyRead(
        uniform_enabled=policy.uniform_enabled,
        uniform_top=policy.uniform_top,
        uniform_bottoms=list(policy.uniform_bottoms),
        uniform_strictness=policy.strictness,
        uniform_threshold=policy.uniform_threshold,
        uniform_description=policy.uniform_policy.description,
        mixing_enabled=policy.mixing_enabled,
        mixing_min_seconds=policy.mixing_min_seconds,
        clips_enabled=policy.clips_enabled,
        merge_minutes=policy.merge_minutes,
        retention_days=policy.retention_days,
        dismissed_retention_days=policy.dismissed_retention_days,
        evidence=_evidence(request),
        rewording_available=rewording_available(settings),
        default_top=DEFAULT_UNIFORM_TOP,
        default_bottoms=list(DEFAULT_UNIFORM_BOTTOMS),
        updated_at=row.updated_at,
        updated_by_name=row.updated_by_name,
    )


def _with_wording(policy: PolicyConfig, wording: UniformWording) -> PolicyConfig:
    """``policy`` with the uniform wording and strictness given in ``wording``."""
    changes: dict[str, Any] = {}
    if wording.uniform_top is not None:
        changes["uniform_top"] = wording.uniform_top
    if wording.uniform_bottoms is not None:
        changes["uniform_bottoms"] = tuple(wording.uniform_bottoms)
    if wording.uniform_strictness is not None:
        changes["uniform_threshold"] = STRICTNESS_THRESHOLDS[Strictness(wording.uniform_strictness)]
    elif wording.uniform_threshold is not None:
        changes["uniform_threshold"] = wording.uniform_threshold
    return replace(policy, **changes)


def _check_wording(request: Request, current: PolicyConfig, new: PolicyConfig) -> None:
    """422 when the new wording cannot be used on this server."""
    if new.same_wording(current):
        return
    settings: Settings = request.app.state.settings
    problem = wording_problem(
        new.uniform_policy, _shipped_bank(), can_encode=rewording_available(settings)
    )
    if problem is not None:
        raise HTTPException(status_code=422, detail=problem)
    manager = _manager(request)
    if manager is not None:
        try:
            manager.prepare_policy(new)
        except RecognitionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("", response_model=PolicyRead, summary="The site's detection policy")
def get_policy(request: Request, _: MonitoringUser, db: Session = Depends(get_db)) -> Any:
    return _read(load_policy(db, request.app.state.settings), request)


@router.patch("", response_model=PolicyRead, summary="Change the site's detection policy")
def update_policy(
    payload: PolicyUpdate, request: Request, admin: AdminUser, db: Session = Depends(get_db)
) -> Any:
    """Takes effect on every running camera within a frame, without a restart. A camera
    whose own switch is off keeps the rule off."""
    settings: Settings = request.app.state.settings
    row = load_policy(db, settings)
    current = PolicyConfig.of(row)
    new = _with_wording(current, payload)
    new = replace(new, **payload.model_dump(include=SWITCHES, exclude_none=True))
    changes = describe_changes(current, new)
    if not changes:
        return _read(row, request)
    _check_wording(request, current, new)
    store_policy(db, row, new, admin)
    audit.record(
        db,
        AuditAction.POLICY_UPDATED,
        actor=admin,
        details={"changes": changes},
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(row)
    logger.info("User %s changed the detection policy: %s", admin.id, sorted(changes))
    manager = _manager(request)
    if manager is not None:
        try:
            manager.set_policy(new)
        except Exception:  # saved; cameras pick it up when they next start
            logger.exception("The new detection policy could not be applied live")
    janitor = getattr(request.app.state, "evidence", None)
    if janitor is not None and RETENTION & changes.keys():
        janitor.wake()  # apply shorter retention now, not at the next hourly clean-up
    return _read(row, request)


@router.post(
    "/preview",
    response_model=PreviewRead,
    summary="Judge a camera's current picture by a uniform description (not saved)",
    responses={
        409: {"description": "Person recognition is not available"},
        422: {"description": "The wording cannot be used on this server"},
        503: {"description": "The camera is not running or has no picture yet"},
    },
)
def preview_uniform(
    payload: PreviewRequest, request: Request, _: AdminUser, db: Session = Depends(get_db)
) -> Any:
    """One look at each person in the camera's newest picture, so administrators see
    what a description does before saving it. Live decisions take several looks."""
    settings: Settings = request.app.state.settings
    if db.get(Camera, payload.camera_id) is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    current = PolicyConfig.of(load_policy(db, settings))
    draft = _with_wording(current, payload)
    if not draft.same_wording(current):
        problem = wording_problem(
            draft.uniform_policy, _shipped_bank(), can_encode=rewording_available(settings)
        )
        if problem is not None:
            raise HTTPException(status_code=422, detail=problem)
    manager = _manager(request)
    if manager is None:
        raise HTTPException(status_code=503, detail="Camera is not running")
    try:
        preview = manager.preview(payload.camera_id, draft)
    except LookupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RecognitionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    image = "data:image/jpeg;base64," + base64.b64encode(preview.jpeg).decode("ascii")
    return PreviewRead(
        camera_id=payload.camera_id,
        image=image,
        width=preview.width,
        height=preview.height,
        uniform_description=draft.uniform_policy.description,
        uniform_threshold=draft.uniform_threshold,
        people=[
            PreviewPersonRead(
                track=p.track, box=p.box, gender=p.gender, uniform=p.uniform, margin=p.margin
            )
            for p in preview.people
        ],
    )
