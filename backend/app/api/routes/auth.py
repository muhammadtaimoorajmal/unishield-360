"""Sign-in, token refresh, sign-out and the current user."""

from __future__ import annotations

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE, CurrentUser, client_ip
from app.core.config import Settings
from app.core.errors import error_response
from app.core.ratelimit import FailureLimiter
from app.core.security import (
    AuthError,
    TokenService,
    hash_password,
    strength_issues,
    verify_password,
)
from app.db import get_db
from app.db.base import utcnow
from app.models import AuditAction, AuditEvent, Role
from app.schemas import (
    AuditEventRead,
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdate,
    RevokedSessions,
    SessionRead,
    TokenResponse,
    UserRead,
)
from app.services import audit
from app.services import auth as auth_service

logger = logging.getLogger("unishield.auth")

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

REFRESH_COOKIE_PATH = "/api/v1/auth"


def _single_line(value: str | None) -> str:
    """Strip line breaks so a client-supplied value cannot forge extra log lines."""
    return (value or "-").replace("\r", "").replace("\n", "")


def _set_session_cookies(
    response: Response, settings: Settings, issued: auth_service.IssuedSession
) -> None:
    secure = settings.secure_cookies
    response.set_cookie(
        ACCESS_COOKIE,
        issued.access.token,
        max_age=issued.access.expires_in,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        issued.refresh_token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=secure,
        samesite="strict",
        path=REFRESH_COOKIE_PATH,
    )
    # Readable by the front end, which echoes it in the X-CSRF-Token header.
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        max_age=settings.refresh_token_days * 86400,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def _clear_session_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
    response.delete_cookie(CSRF_COOKIE, path="/")


def _token_response(issued: auth_service.IssuedSession) -> TokenResponse:
    return TokenResponse(
        access_token=issued.access.token,
        expires_in=issued.access.expires_in,
        user=UserRead.model_validate(issued.user),
    )


@router.post("/login", response_model=TokenResponse, summary="Sign in with email and password")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    limiter: FailureLimiter = request.app.state.login_limiter
    ip = client_ip(request) or "unknown"
    keys = (f"ip:{ip}", f"account:{payload.email}")
    retry_after = limiter.retry_after(*keys)
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-in attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user = auth_service.authenticate(db, payload.email, payload.password)
    if user is None:
        limiter.record_failure(*keys)
        logger.info("Failed sign-in for %s from %s", _single_line(payload.email), _single_line(ip))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password"
        )

    limiter.reset(f"account:{payload.email}")
    user.last_login_at = utcnow()
    issued = auth_service.issue_session(
        db,
        request.app.state.tokens,
        user,
        user_agent=request.headers.get("User-Agent"),
        ip_address=ip,
    )
    audit.record(db, AuditAction.SIGNED_IN, actor=user, target=user, ip_address=ip)
    db.commit()
    logger.info("User %s signed in from %s", user.id, ip)
    _set_session_cookies(response, request.app.state.settings, issued)
    return _token_response(issued)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Exchange the refresh cookie for new tokens",
)
def refresh(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> TokenResponse | Response:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh token")
    tokens: TokenService = request.app.state.tokens
    try:
        issued = auth_service.rotate(
            db,
            tokens,
            token,
            user_agent=request.headers.get("User-Agent"),
            ip_address=client_ip(request),
        )
    except AuthError as exc:
        # Returned (not raised) so the cookie-clearing headers reach the client.
        error = error_response(status.HTTP_401_UNAUTHORIZED, str(exc))
        _clear_session_cookies(error)
        return error
    db.commit()
    _set_session_cookies(response, request.app.state.settings, issued)
    return _token_response(issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        user = auth_service.session_user(db, token)
        auth_service.end_session(db, token)
        if user is not None:
            audit.record(
                db, AuditAction.SIGNED_OUT, actor=user, target=user, ip_address=client_ip(request)
            )
        db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response)
    return response


@router.get("/me", response_model=UserRead, summary="The signed-in user")
def me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change your password (signs out every session)",
)
def change_password(
    payload: ChangePasswordRequest,
    user: CurrentUser,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    if not verify_password(user.password_hash, payload.current_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect"
        )
    problems = strength_issues(payload.new_password, email=user.email, name=user.name)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password " + "; ".join(problems),
        )
    user.password_hash = hash_password(payload.new_password)
    auth_service.revoke_all(db, user.id)
    audit.record(
        db, AuditAction.PASSWORD_CHANGED, actor=user, target=user, ip_address=client_ip(request)
    )
    db.commit()
    logger.info("User %s changed their password", user.id)
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response)
    return response


# --------------------------------------------------------------------------- own account
@router.patch("/me", response_model=UserRead, summary="Update your own profile")
def update_profile(
    payload: ProfileUpdate, user: CurrentUser, request: Request, db: Session = Depends(get_db)
) -> UserRead:
    new_name = payload.name if payload.name is not None and payload.name != user.name else None
    if new_name is not None and user.role is Role.STUDENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student profiles are managed by the institution",
        )
    dirty = False
    if new_name is not None:
        audit.record(
            db,
            AuditAction.PROFILE_UPDATED,
            actor=user,
            target=user,
            details=audit.changes({"name": user.name}, {"name": new_name}),
            ip_address=client_ip(request),
        )
        user.name = new_name
        dirty = True
    # The interface language is a preference, not an access change: it is not audited.
    if payload.locale is not None and payload.locale != user.locale:
        user.locale = payload.locale
        dirty = True
    if dirty:
        db.commit()
        db.refresh(user)
    return UserRead.model_validate(user)


@router.get("/sessions", response_model=list[SessionRead], summary="Your signed-in devices")
def list_sessions(
    user: CurrentUser, request: Request, db: Session = Depends(get_db)
) -> list[SessionRead]:
    current = auth_service.family_of(db, request.cookies.get(REFRESH_COOKIE))
    return [
        SessionRead(
            id=session.family_id,
            signed_in_at=session.signed_in_at,
            last_active_at=session.last_active_at,
            expires_at=session.expires_at,
            user_agent=session.user_agent,
            ip_address=session.ip_address,
            current=session.family_id == current,
        )
        for session in auth_service.active_sessions(db, user.id)
    ]


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Sign out one of your devices",
)
def revoke_session(
    session_id: str, user: CurrentUser, request: Request, db: Session = Depends(get_db)
) -> Response:
    if session_id == auth_service.family_of(db, request.cookies.get(REFRESH_COOKIE)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This is the session you are using; sign out instead",
        )
    if not auth_service.revoke_user_family(db, user.id, session_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    audit.record(
        db,
        AuditAction.SESSION_REVOKED,
        actor=user,
        target=user,
        details={"sessions": 1},
        ip_address=client_ip(request),
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sessions/revoke-others",
    response_model=RevokedSessions,
    summary="Sign out every device except this one",
)
def revoke_other_sessions(
    user: CurrentUser, request: Request, db: Session = Depends(get_db)
) -> RevokedSessions:
    current = auth_service.family_of(db, request.cookies.get(REFRESH_COOKIE))
    revoked = auth_service.revoke_other_families(db, user.id, current)
    if revoked:
        audit.record(
            db,
            AuditAction.SESSION_REVOKED,
            actor=user,
            target=user,
            details={"sessions": revoked},
            ip_address=client_ip(request),
        )
    db.commit()
    return RevokedSessions(revoked=revoked)


@router.get(
    "/activity",
    response_model=list[AuditEventRead],
    summary="Recent sign-ins and changes to your account",
)
def my_activity(
    user: CurrentUser, limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)
) -> list[AuditEvent]:
    return (
        db.query(AuditEvent)
        .filter(AuditEvent.target_id == user.id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .all()
    )
