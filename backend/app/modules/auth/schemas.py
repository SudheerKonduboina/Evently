"""Strict request and response schemas for authentication endpoints."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.constants import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.modules.users.schemas import UserPublicResponse


class RegisterRequest(BaseModel):
    """Public customer registration payload forbidding role injection."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("name")
    @classmethod
    def validate_non_blank_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Name must not be empty.")
        return trimmed

    @field_validator("password")
    @classmethod
    def validate_non_blank_password(cls, value: str) -> str:
        # Reject all-whitespace secrets while preserving spaces inside valid passphrases.
        if not value.strip():
            raise ValueError("Password must not be entirely whitespace.")
        return value


class LoginRequest(BaseModel):
    """Customer or administrator credential login payload."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class AuthTokenPayload(BaseModel):
    """Authenticated session response data without raw refresh token."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: UserPublicResponse


class LogoutPayload(BaseModel):
    """Logout confirmation payload."""

    logged_out: bool = True
