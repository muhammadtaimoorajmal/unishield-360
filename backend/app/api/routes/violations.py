from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Violation, ViolationStatus
from app.schemas import ViolationRead

router = APIRouter(prefix="/api/v1/violations", tags=["Violations"])


@router.get("", response_model=list[ViolationRead], summary="List violations, newest first")
def list_violations(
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
    status: ViolationStatus = Query(...),
    db: Session = Depends(get_db),
) -> Violation:
    violation = db.get(Violation, violation_id)
    if violation is None:
        raise HTTPException(status_code=404, detail="Violation not found")
    violation.status = status.value
    db.commit()
    db.refresh(violation)
    return violation
