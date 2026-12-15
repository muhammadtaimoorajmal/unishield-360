"""Sign-in, token refresh, sign-out and the current user."""

from __future__ import annotations

import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE, CurrentUser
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
from app.schemas import ChangePasswordRequest, LoginRequest, TokenResponse, UserRead
from app.services import auth as auth_service

logger = logging.getLogger("unishield.auth")

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

REFRESH_COOKIE_PATH = "/api/v1/auth"


def _single_line(value: str | None) -> str:
    """Strip line breaks so a client-supplied value cannot forge extra log lines."""
    return (value or "-").replace("\r", "").replace("\n", "")


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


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
    ip = _client_ip(request) or "unknown"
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
            ip_address=_client_ip(request),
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
        auth_service.end_session(db, token)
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
    db.commit()
    logger.info("User %s changed their password", user.id)
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_session_cookies(response)
    return response
