from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import Locale
from app.schemas.user import UserRead


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def _lower(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class TokenResponse(BaseModel):
    """The access token is also set as an HttpOnly cookie; the refresh token only is."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class SessionRead(BaseModel):
    """A signed-in device."""

    id: str = Field(description="Session identifier (used to sign the device out)")
    signed_in_at: datetime
    last_active_at: datetime
    expires_at: datetime
    user_agent: str | None = None
    ip_address: str | None = None
    current: bool = Field(description="True for the session making this request")


class RevokedSessions(BaseModel):
    revoked: int


class ProfileUpdate(BaseModel):
    """Fields people may change on their own account. Omitted fields are kept.

    Everyone may choose their interface language; students cannot rename themselves,
    because their record belongs to the institution.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    locale: Locale | None = None
