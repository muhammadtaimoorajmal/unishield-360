"""Sign-in sessions: issuing, rotating and revoking refresh tokens."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import (
    AccessToken,
    AuthError,
    TokenService,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    new_token_family,
    password_needs_rehash,
    verify_password,
)
from app.db.base import utcnow
from app.models import RefreshToken, User

logger = logging.getLogger("unishield.auth")


@dataclass(frozen=True)
class IssuedSession:
    user: User
    access: AccessToken
    refresh_token: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


def authenticate(db: Session, email: str, password: str) -> User | None:
    """Return the user for valid credentials, or ``None``. Upgrades outdated hashes."""
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if not verify_password(user.password_hash if user else None, password):
        return None
    assert user is not None and user.password_hash is not None
    if not user.is_active:
        return None
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


def issue_session(
    db: Session,
    tokens: TokenService,
    user: User,
    *,
    family_id: str | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> IssuedSession:
    """Create an access token and a new refresh token (in ``family_id`` if rotating)."""
    refresh = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(refresh),
            family_id=family_id or new_token_family(),
            expires_at=utcnow() + tokens.refresh_lifetime,
            user_agent=(user_agent or "")[:255] or None,
            ip_address=ip_address,
        )
    )
    return IssuedSession(user, tokens.create_access_token(user.id), refresh)


def revoke_family(db: Session, family_id: str) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def revoke_all(db: Session, user_id: int) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def rotate(
    db: Session,
    tokens: TokenService,
    refresh_token: str,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> IssuedSession:
    """Exchange a refresh token for a new pair. Detects reuse of rotated tokens."""
    stored = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh_token))
    )
    if stored is None:
        raise AuthError("Invalid refresh token")
    if stored.revoked_at is not None:
        # A rotated token was presented again: either the client or an attacker holds
        # a stolen copy. End the whole sign-in so both must authenticate again.
        logger.warning("Refresh token reuse detected for user %s; revoking session", stored.user_id)
        revoke_family(db, stored.family_id)
        db.commit()
        raise AuthError("Refresh token has already been used")
    if stored.expires_at <= utcnow():
        raise AuthError("Refresh token expired")
    user = stored.user
    if not user.is_active:
        raise AuthError("Account is disabled")

    stored.revoked_at = utcnow()
    return issue_session(
        db,
        tokens,
        user,
        family_id=stored.family_id,
        user_agent=user_agent,
        ip_address=ip_address,
    )


def end_session(db: Session, refresh_token: str) -> None:
    stored = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh_token))
    )
    if stored is not None:
        revoke_family(db, stored.family_id)
