"""User administration (administrators only)."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.security import hash_password, password_problems
from app.db import get_db
from app.models import Role, User
from app.schemas import UserCreate, UserRead, UserUpdate
from app.services import auth as auth_service

router = APIRouter(prefix="/api/v1/users", tags=["Users"])
logger = logging.getLogger("unishield.users")

AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]


def _validated_password_hash(password: str, *, email: str | None, name: str) -> str:
    if not email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A user needs an email address to sign in with a password",
        )
    problems = password_problems(password, email=email, name=name)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Password " + "; ".join(problems),
        )
    return hash_password(password)


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("", response_model=list[UserRead], summary="List users")
def list_users(
    _: AdminUser,
    role: Role | None = None,
    search: str | None = Query(
        default=None, min_length=1, max_length=120, description="Name, email or roll number"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[User]:
    query = db.query(User)
    if role is not None:
        query = query.filter(User.role == role)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                User.name.ilike(pattern),
                User.email.ilike(pattern),
                User.student_roll_no.ilike(pattern),
            )
        )
    return query.order_by(User.id).offset(skip).limit(limit).all()


@router.get("/{user_id}", response_model=UserRead, summary="Get one user")
def get_user(user_id: int, _: AdminUser, db: Session = Depends(get_db)) -> User:
    return _get_user_or_404(db, user_id)


@router.post("", response_model=UserRead, status_code=201, summary="Create a user")
def create_user(payload: UserCreate, admin: AdminUser, db: Session = Depends(get_db)) -> User:
    data = payload.model_dump(exclude={"password"})
    user = User(**data)
    if payload.password is not None:
        user.password_hash = _validated_password_hash(
            payload.password, email=payload.email, name=payload.name
        )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Admin %s created user %s (%s)", admin.id, user.id, user.role)
    return user


@router.patch("/{user_id}", response_model=UserRead, summary="Update a user")
def update_user(
    user_id: int, payload: UserUpdate, admin: AdminUser, db: Session = Depends(get_db)
) -> User:
    user = _get_user_or_404(db, user_id)
    changes = payload.model_dump(exclude_unset=True, exclude={"password"})

    if user.id == admin.id:
        if changes.get("role") not in (None, Role.ADMIN):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="You cannot remove your own admin role"
            )
        if changes.get("is_active") is False:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You cannot deactivate your own account",
            )
    for field in ("name", "role", "is_active"):
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{field} cannot be null",
            )

    for field, value in changes.items():
        setattr(user, field, value)

    revoke = changes.get("is_active") is False
    if payload.password is not None:
        user.password_hash = _validated_password_hash(
            payload.password, email=user.email, name=user.name
        )
        revoke = True
    elif "email" in changes and user.email is None and user.password_hash:
        # Without an email the account can no longer sign in; end its sessions.
        revoke = True
    if revoke:
        auth_service.revoke_all(db, user.id)

    db.commit()
    db.refresh(user)
    logger.info("Admin %s updated user %s (%s)", admin.id, user.id, ", ".join(sorted(changes)))
    return user
