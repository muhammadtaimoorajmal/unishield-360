"""Authentication and authorisation dependencies.

A request is authenticated by an access token, sent either as

* ``Authorization: Bearer <token>`` (API clients, scripts, tests), or
* the ``unishield_access`` HttpOnly cookie set at sign-in (the web app, including
  ``<img>`` evidence and the MJPEG stream, which cannot send headers).

Cookies are sent by the browser automatically, so cookie-authenticated requests that
change state must also prove they come from our own front end: the CSRF token from the
readable ``unishield_csrf`` cookie has to be echoed in the ``X-CSRF-Token`` header
(double-submit pattern). Bearer requests need no CSRF token.
"""

from __future__ import annotations

import hmac
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, WebSocket, status
from sqlalchemy.orm import Session

from app.core.security import AuthError, TokenService
from app.db import get_db
from app.models import Role, User

ACCESS_COOKIE = "unishield_access"
REFRESH_COOKIE = "unishield_refresh"
CSRF_COOKIE = "unishield_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

#: Administrator-level access. Owners can do everything administrators can.
ADMINS = (Role.OWNER, Role.ADMIN)
STAFF = (*ADMINS, Role.FACULTY)
MONITORING = (*ADMINS, Role.SECURITY)


def client_ip(request: Request) -> str | None:
    """The caller's address (behind the proxy, uvicorn's proxy-header support sets it)."""
    return request.client.host if request.client else None


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return token.strip()


def _user_from_token(token: str, tokens: TokenService, db: Session) -> User:
    try:
        user_id = tokens.decode_access_token(token)
    except AuthError as exc:
        raise _unauthorized(str(exc)) from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Account is disabled or no longer exists")
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    tokens: TokenService = request.app.state.tokens
    token = _bearer_token(request.headers.get("Authorization"))
    if token is None:
        token = request.cookies.get(ACCESS_COOKIE)
        if token is None:
            raise _unauthorized()
        if request.method not in SAFE_METHODS:
            cookie = request.cookies.get(CSRF_COOKIE, "")
            header = request.headers.get(CSRF_HEADER, "")
            if not cookie or not hmac.compare_digest(cookie, header):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid"
                )
    user = _user_from_token(token, tokens, db)
    request.state.user = user
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[..., User]:
    """Dependency factory: the current user must have one of ``roles``."""
    allowed = frozenset(roles)

    def dependency(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return user

    return dependency


def ensure_self_or_staff(user: User, student_id: int) -> None:
    """Students may only read their own records; staff may read anyone's."""
    if user.role in STAFF or user.id == student_id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your record")


def authenticate_websocket(
    websocket: WebSocket, db: Session, roles: tuple[Role, ...]
) -> User | None:
    """Authenticate a WebSocket handshake by bearer header or session cookie.

    Browsers attach cookies to cross-site WebSocket handshakes and CORS does not apply,
    so a cookie is only accepted when the handshake's ``Origin`` is an allowed origin
    (protection against cross-site WebSocket hijacking).
    """
    tokens: TokenService = websocket.app.state.tokens
    token = _bearer_token(websocket.headers.get("Authorization"))
    if token is None:
        token = websocket.cookies.get(ACCESS_COOKIE)
        if token is None:
            return None
        origin = websocket.headers.get("Origin")
        if origin is not None and origin not in websocket.app.state.settings.cors_origins:
            return None
    try:
        user = _user_from_token(token, tokens, db)
    except HTTPException:
        return None
    return user if user.role in roles else None
