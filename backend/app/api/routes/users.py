"""User administration for administrators and owners.

Administrators manage faculty, security officers and students. Only owners can create
or change administrator and owner accounts (see ``app.services.access``). Every change
is written to the audit trail.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import ADMINS, client_ip, require_roles
from app.core.security import hash_password, strength_issues
from app.db import get_db
from app.models import AuditAction, AuditEvent, Role, User
from app.schemas import AuditEventRead, UserCreate, UserRead, UserUpdate
from app.services import access, audit
from app.services import auth as auth_service

router = APIRouter(prefix="/api/v1/users", tags=["Users"])
audit_router = APIRouter(prefix="/api/v1/audit", tags=["Audit"])
logger = logging.getLogger("unishield.users")

AdminUser = Annotated[User, Depends(require_roles(*ADMINS))]

#: Profile fields tracked in the audit trail when they change.
TRACKED_FIELDS = (
    "name",
    "role",
    "gender",
    "email",
    "student_roll_no",
    "department",
    "semester",
    "section",
    "is_active",
)


def _validated_password_hash(password: str, *, email: str | None, name: str) -> str:
    if not email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A user needs an email address to sign in with a password",
        )
    problems = strength_issues(password, email=email, name=name)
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


def _enforce(check: Any, *args: Any, **kwargs: Any) -> None:
    try:
        check(*args, **kwargs)
    except access.AccessViolation as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


def _snapshot(user: User) -> dict[str, Any]:
    return {field: getattr(user, field) for field in TRACKED_FIELDS}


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
def create_user(
    payload: UserCreate, admin: AdminUser, request: Request, db: Session = Depends(get_db)
) -> User:
    _enforce(access.check_create, admin, payload.role)
    data = payload.model_dump(exclude={"password"})
    user = User(**data)
    if payload.password is not None:
        user.password_hash = _validated_password_hash(
            payload.password, email=payload.email, name=payload.name
        )
    db.add(user)
    db.flush()
    audit.record(
        db,
        AuditAction.USER_CREATED,
        actor=admin,
        target=user,
        details={"role": user.role.value, "can_sign_in": user.can_sign_in},
        ip_address=client_ip(request),
    )
    db.commit()
    db.refresh(user)
    logger.info("User %s created user %s (%s)", admin.id, user.id, user.role)
    return user


@router.patch("/{user_id}", response_model=UserRead, summary="Update a user")
def update_user(
    user_id: int,
    payload: UserUpdate,
    admin: AdminUser,
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    user = _get_user_or_404(db, user_id)
    changes = payload.model_dump(exclude_unset=True, exclude={"password"})
    for field in ("name", "role", "is_active"):
        if field in changes and changes[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{field} cannot be null",
            )
    _enforce(
        access.check_update,
        admin,
        user,
        new_role=changes.get("role"),
        deactivate=changes.get("is_active") is False,
    )

    before = _snapshot(user)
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

    _record_update(db, admin, user, before, client_ip(request), password=payload.password)
    db.commit()
    db.refresh(user)
    logger.info("User %s updated user %s (%s)", admin.id, user.id, ", ".join(sorted(changes)))
    return user


def _record_update(
    db: Session,
    actor: User,
    user: User,
    before: dict[str, Any],
    ip: str | None,
    *,
    password: str | None,
) -> None:
    """One audit event per kind of change, so access changes stand out in the log."""
    diff = audit.changes(before, _snapshot(user))
    if "role" in diff:
        audit.record(
            db,
            AuditAction.ROLE_CHANGED,
            actor=actor,
            target=user,
            details={"role": diff.pop("role")},
            ip_address=ip,
        )
    if "is_active" in diff:
        active = diff.pop("is_active")[1]
        action = AuditAction.USER_REACTIVATED if active else AuditAction.USER_DEACTIVATED
        audit.record(db, action, actor=actor, target=user, ip_address=ip)
    if password is not None:
        audit.record(db, AuditAction.PASSWORD_RESET, actor=actor, target=user, ip_address=ip)
    if diff:
        audit.record(
            db, AuditAction.USER_UPDATED, actor=actor, target=user, details=diff, ip_address=ip
        )


@audit_router.get("", response_model=list[AuditEventRead], summary="Audit trail")
def list_audit_events(
    _: AdminUser,
    action: AuditAction | None = None,
    user_id: int | None = Query(
        default=None, description="Events where this user acted or was affected"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    query = db.query(AuditEvent)
    if action is not None:
        query = query.filter(AuditEvent.action == action)
    if user_id is not None:
        query = query.filter(or_(AuditEvent.actor_id == user_id, AuditEvent.target_id == user_id))
    return (
        query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
