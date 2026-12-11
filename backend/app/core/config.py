"""Typed, environment-driven application configuration with startup safety checks."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import EmailStr, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_TOKEN = "CHANGE_ME"  # noqa: S105
_MIN_SECRET_LENGTH = 32
_LOCAL_SMTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _validate_http_origin(value: str, field_name: str) -> str:
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{field_name} must be a valid http or https URL.")
    return value.strip().rstrip("/")


class Settings(BaseSettings):
    """Validated application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "EventPass"
    app_version: str = "1.0.0"
    app_env: Literal["development", "test"] = "development"
    app_debug: bool = False

    database_url: SecretStr
    test_database_url: SecretStr | None = None

    jwt_secret_key: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "event-booking-api"
    jwt_audience: str = "event-booking-client"
    access_token_expire_minutes: int = Field(default=15, gt=0)
    refresh_token_expire_days: int = Field(default=7, gt=0)
    session_max_age_days: int = Field(default=30, gt=0)
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    ticket_signing_secret: SecretStr
    ticket_token_version: str = Field(default="v1", min_length=1, max_length=16)

    frontend_origin: str = "http://localhost:5173"
    frontend_base_url: str = "http://localhost:5173"
    cors_allowed_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    app_timezone: str = "Asia/Kolkata"
    ticket_currency: str = Field(default="INR", min_length=3, max_length=3)

    media_root: Path = Path("storage/event_images")
    media_max_upload_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    media_max_width: int = Field(default=4096, gt=0)
    media_max_height: int = Field(default=4096, gt=0)
    media_max_pixels: int = Field(default=16_777_216, gt=0)
    media_cover_max_width: int = Field(default=1600, gt=0)
    media_thumbnail_max_width: int = Field(default=480, gt=0)
    media_cover_quality: int = Field(default=85, ge=1, le=100)
    media_thumbnail_quality: int = Field(default=80, ge=1, le=100)
    media_orphan_grace_hours: int = Field(default=24, ge=0)
    media_public_cache_seconds: int = Field(default=86400, ge=0)

    request_max_json_bytes: int = Field(default=1_048_576, gt=0)
    request_max_multipart_bytes: int = Field(default=6_291_456, gt=0)
    rate_limit_enabled: bool = True

    db_pool_size: int = Field(default=5, gt=0)
    db_max_overflow: int = Field(default=5, ge=0)
    db_pool_timeout_seconds: int = Field(default=10, gt=0)
    database_health_timeout_seconds: int = Field(default=3, gt=0)

    email_enabled: bool = False
    email_backend: Literal["console", "smtp", "fake"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    smtp_security: Literal["none", "starttls", "ssl"] = "none"
    smtp_timeout_seconds: int = Field(default=10, gt=0)
    email_from_address: EmailStr = "no-reply@example.com"
    email_from_name: str = "EventPass"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if not raw or _PLACEHOLDER_TOKEN in raw:
            raise ValueError("database_url must not be empty or contain CHANGE_ME.")
        return value

    @field_validator("jwt_secret_key", "ticket_signing_secret")
    @classmethod
    def validate_signing_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if _PLACEHOLDER_TOKEN in raw or len(raw) < _MIN_SECRET_LENGTH:
            raise ValueError(
                f"Signing secret must be at least {_MIN_SECRET_LENGTH} characters "
                "and must not contain placeholder values."
            )
        return value

    @field_validator("frontend_origin", "frontend_base_url")
    @classmethod
    def validate_frontend_url(cls, value: str) -> str:
        return _validate_http_origin(value, "frontend URL")

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        if not origins:
            raise ValueError("cors_allowed_origins must contain at least one origin.")
        cleaned: list[str] = []
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard '*' origin is forbidden with credentialed requests.")
            cleaned.append(_validate_http_origin(origin, "cors_allowed_origins"))
        return cleaned

    @field_validator("app_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {value}") from exc
        return value

    @field_validator("ticket_currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 3 or not normalized.isalpha():
            raise ValueError("ticket_currency must be a 3-letter ISO currency code.")
        return normalized

    @model_validator(mode="after")
    def validate_cross_field_rules(self) -> "Settings":
        if self.session_max_age_days < self.refresh_token_expire_days:
            raise ValueError("session_max_age_days must be >= refresh_token_expire_days.")

        if self.email_enabled and self.email_backend == "smtp":
            host = self.smtp_host.strip().lower()
            if not host:
                raise ValueError("smtp_host is required when SMTP email backend is enabled.")
            if host not in _LOCAL_SMTP_HOSTS:
                if self.smtp_security == "none":
                    raise ValueError("External SMTP connections require starttls or ssl.")
                password = self.smtp_password.get_secret_value() if self.smtp_password else ""
                if not self.smtp_username.strip() or not password.strip():
                    raise ValueError("External SMTP connections require username and password.")
        return self
