"""Passwords, access tokens and refresh tokens.

* Passwords are hashed with **Argon2id** (the OWASP recommendation) and transparently
  re-hashed when the hashing parameters are strengthened.
* Access tokens are short-lived **JWTs** (HS256) carrying the user id. Authorisation
  always re-reads the user from the database, so deactivating a user or changing a role
  takes effect immediately.
* Refresh tokens are opaque random strings. Only their SHA-256 hash is stored.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings

logger = logging.getLogger("unishield.auth")

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

_hasher = PasswordHasher()
# Verified when the user does not exist, so response times do not reveal which
# email addresses have accounts.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


class AuthError(Exception):
    """Invalid, expired or malformed credentials."""


# --------------------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-effort check; ``None`` (no password set) never matches."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_problems(
    password: str, *, email: str | None = None, name: str | None = None
) -> list[str]:
    """Human-readable reasons a password is too weak (empty list = acceptable).

    Follows NIST SP 800-63B: length matters most; no arbitrary composition rules.
    """
    problems = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"must be at least {PASSWORD_MIN_LENGTH} characters")
    if len(password) > PASSWORD_MAX_LENGTH:
        problems.append(f"must be at most {PASSWORD_MAX_LENGTH} characters")
    if password and len(set(password)) < 4:
        problems.append("must not repeat the same few characters")
    lowered = password.lower()
    for personal in (email.split("@")[0] if email else None, name):
        if personal and len(personal) >= 4 and personal.lower() in lowered:
            problems.append("must not contain your name or email address")
            break
    return problems


# --------------------------------------------------------------------------- tokens
@dataclass(frozen=True)
class AccessToken:
    token: str
    expires_at: datetime
    expires_in: int


class TokenService:
    def __init__(self, secret: str, access_minutes: int, refresh_days: int) -> None:
        self._secret = secret
        self.access_lifetime = timedelta(minutes=access_minutes)
        self.refresh_lifetime = timedelta(days=refresh_days)

    @classmethod
    def from_settings(cls, settings: Settings) -> TokenService:
        if settings.secret_key is not None:
            secret = settings.secret_key.get_secret_value()
        else:
            secret = secrets.token_urlsafe(48)
            logger.warning(
                "UNISHIELD_SECRET_KEY is not set: using a random key. Everyone is signed "
                "out whenever the server restarts. Set it in backend/.env."
            )
        return cls(secret, settings.access_token_minutes, settings.refresh_token_days)

    def create_access_token(self, user_id: int, *, now: datetime | None = None) -> AccessToken:
        now = now or datetime.now(UTC)
        expires_at = now + self.access_lifetime
        claims = {
            "sub": str(user_id),
            "type": ACCESS_TOKEN_TYPE,
            "iat": now,
            "exp": expires_at,
            "jti": secrets.token_hex(8),
        }
        token = jwt.encode(claims, self._secret, algorithm=JWT_ALGORITHM)
        return AccessToken(token, expires_at, int(self.access_lifetime.total_seconds()))

    def decode_access_token(self, token: str) -> int:
        """Return the user id, or raise :class:`AuthError`."""
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[JWT_ALGORITHM],
                options={"require": ["sub", "exp", "iat", "type"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("Access token expired") from exc
        except jwt.PyJWTError as exc:
            raise AuthError("Invalid access token") from exc
        if claims.get("type") != ACCESS_TOKEN_TYPE:
            raise AuthError("Invalid access token")
        try:
            return int(claims["sub"])
        except (TypeError, ValueError) as exc:
            raise AuthError("Invalid access token") from exc


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token_family() -> str:
    return secrets.token_hex(16)
