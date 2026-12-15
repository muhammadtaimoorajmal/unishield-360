from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import MONITORING, require_roles
from app.db import get_db
from app.db.base import utcnow
from app.models import User, Violation, ViolationStatus, ViolationType
from app.schemas import ViolationRead, ViolationSummary

router = APIRouter(prefix="/api/v1/violations", tags=["Violations"])
logger = logging.getLogger("unishield.violations")

MonitoringUser = Annotated[User, Depends(require_roles(*MONITORING))]


@router.get("", response_model=list[ViolationRead], summary="List violations, newest first")
def list_violations(
    _: MonitoringUser,
    status: ViolationStatus | None = Query(None, description="Only events with this status"),
    type: ViolationType | None = Query(None, description="Only events of this policy type"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Violation]:
    query = db.query(Violation)
    if status is not None:
        query = query.filter(Violation.status == status.value)
    if type is not None:
        query = query.filter(Violation.type == type.value)
    return (
        query.order_by(Violation.timestamp.desc(), Violation.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/summary",
    response_model=ViolationSummary,
    summary="Event counts for dashboards",
)
def violation_summary(
    _: MonitoringUser,
    since: datetime = Query(
        ...,
        description=(
            "Start of the period to count, e.g. local midnight as an ISO 8601 timestamp "
            "with its offset. A timestamp without an offset is taken as UTC."
        ),
    ),
    db: Session = Depends(get_db),
) -> ViolationSummary:
    pending = (
        db.query(func.count(Violation.id))
        .filter(Violation.status == ViolationStatus.PENDING.value)
        .scalar()
    )
    rows = (
        db.query(Violation.type, Violation.status, func.count(Violation.id))
        .filter(Violation.timestamp >= since)
        .group_by(Violation.type, Violation.status)
        .all()
    )
    by_type = {kind.value: 0 for kind in ViolationType}
    by_status = {state.value: 0 for state in ViolationStatus}
    for kind, state, count in rows:
        by_type[kind] += count
        by_status[state] += count
    return ViolationSummary(
        since=since,
        pending=pending or 0,
        total=sum(by_type.values()),
        by_type=by_type,
        by_status=by_status,
    )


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
