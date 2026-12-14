from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas import UserCreate, UserRead

router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.get("", response_model=list[UserRead], summary="List users")
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[User]:
    return db.query(User).order_by(User.id).offset(skip).limit(limit).all()


@router.post("", response_model=UserRead, status_code=201, summary="Create a user")
def create_user(payload: UserCreate, db: Session = Depends(get_db)) -> User:
    user = User(**payload.model_dump(mode="json"))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
