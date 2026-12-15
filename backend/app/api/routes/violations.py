from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import MONITORING, require_roles
from app.db import get_db
from app.db.base import utcnow
from app.models import User, Violation, ViolationStatus
from app.schemas import ViolationRead

router = APIRouter(prefix="/api/v1/violations", tags=["Violations"])
logger = logging.getLogger("unishield.violations")

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]


@router.get("", response_model=list[ViolationRead], summary="List violations, newest first")
def list_violations(
    _: MonitoringUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Violation]:
    return db.query(Violation).order_by(Violation.timestamp.desc()).offset(skip).limit(limit).all()


@router.post(
    "/{violation_id}/review",
    response_model=ViolationRead,
    summary="Confirm, dismiss or reopen a violation",
)
def review_violation(
    violation_id: int,
    reviewer: MonitoringUser,
    status: ViolationStatus = Query(...),
    db: Session = Depends(get_db),
) -> Violation:
    violation = db.get(Violation, violation_id)
    if violation is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    violation.status = status.value
    if status is ViolationStatus.PENDING:
        # Reopened: it has not been reviewed any more.
        violation.reviewed_by_id = None
        violation.reviewed_at = None
    else:
        violation.reviewed_by_id = reviewer.id
        violation.reviewed_at = utcnow()
    db.commit()
    db.refresh(violation)
    logger.info("User %s marked violation %s as %s", reviewer.id, violation.id, status.value)
    return violation
