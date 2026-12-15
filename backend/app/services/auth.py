"""Sign-in sessions: issuing, rotating and revoking refresh tokens."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, update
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


# --------------------------------------------------------------------------- active sessions
@dataclass(frozen=True)
class ActiveSession:
    """One signed-in device: a refresh-token family that still has a usable token."""

    family_id: str
    signed_in_at: datetime
    last_active_at: datetime
    expires_at: datetime
    user_agent: str | None
    ip_address: str | None


def active_sessions(db: Session, user_id: int) -> list[ActiveSession]:
    """The user's signed-in devices, most recently active first.

    Each family has at most one live token (rotation revokes the previous one), so the
    live token carries the latest activity; the family's first token marks the sign-in.
    """
    now = utcnow()
    live = db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
    ).all()
    if not live:
        return []
    started = dict(
        db.execute(
            select(RefreshToken.family_id, func.min(RefreshToken.created_at))
            .where(RefreshToken.family_id.in_({token.family_id for token in live}))
            .group_by(RefreshToken.family_id)
        ).all()
    )
    sessions = {}
    for token in live:
        current = sessions.get(token.family_id)
        if current is None or token.created_at > current.last_active_at:
            signed_in = started.get(token.family_id) or token.created_at
            sessions[token.family_id] = ActiveSession(
                family_id=token.family_id,
                signed_in_at=_aware(signed_in),
                last_active_at=token.created_at,
                expires_at=token.expires_at,
                user_agent=token.user_agent,
                ip_address=token.ip_address,
            )
    return sorted(sessions.values(), key=lambda item: item.last_active_at, reverse=True)


def _aware(value: datetime) -> datetime:
    # Aggregates bypass the UTCDateTime column type and come back naive (stored as UTC).
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def family_of(db: Session, refresh_token: str | None) -> str | None:
    """The family of a refresh token, or ``None`` when it is unknown."""
    if not refresh_token:
        return None
    return db.scalar(
        select(RefreshToken.family_id).where(
            RefreshToken.token_hash == hash_refresh_token(refresh_token)
        )
    )


def revoke_user_family(db: Session, user_id: int, family_id: str) -> bool:
    """Sign out one of the user's devices. Returns ``False`` if it is not theirs or not live."""
    result = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    )
    return result.rowcount > 0


def revoke_other_families(db: Session, user_id: int, keep_family: str | None) -> int:
    """Sign out every device except ``keep_family``. Returns how many sessions ended."""
    families = {session.family_id for session in active_sessions(db, user_id)}
    families.discard(keep_family)  # type: ignore[arg-type]
    for family in families:
        revoke_family(db, family)
    return len(families)


def session_user(db: Session, refresh_token: str) -> User | None:
    """The owner of a refresh token, whether or not the token is still live."""
    return db.scalar(
        select(User)
        .join(RefreshToken, RefreshToken.user_id == User.id)
        .where(RefreshToken.token_hash == hash_refresh_token(refresh_token))
    )
