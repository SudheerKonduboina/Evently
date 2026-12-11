"""Unit tests for typed application configuration validation (CFG-001..CFG-012).

AI-assisted test specification reviewed against Part 3 Sections 7, 8, and 10.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _valid_env(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+psycopg://event_test:strong-test-pass@localhost:5432/event_booking_test",
        "jwt_secret_key": "a" * 48,
        "ticket_signing_secret": "b" * 48,
        "frontend_origin": "http://localhost:5173",
        "frontend_base_url": "http://localhost:5173",
        "cors_allowed_origins": ["http://localhost:5173"],
    }
    base.update(overrides)
    return base


@pytest.mark.unit
def test_valid_configuration_is_accepted() -> None:
    settings = Settings(**_valid_env())

    assert settings.app_env == "test"
    assert settings.access_token_expire_minutes == 15
    assert settings.ticket_currency == "INR"
    assert settings.app_timezone == "Asia/Kolkata"


@pytest.mark.unit
def test_missing_database_url_is_rejected() -> None:
    env = _valid_env()
    env.pop("database_url")

    with pytest.raises(ValidationError):
        Settings(**env)


@pytest.mark.unit
def test_missing_jwt_secret_is_rejected() -> None:
    env = _valid_env()
    env.pop("jwt_secret_key")

    with pytest.raises(ValidationError):
        Settings(**env)


@pytest.mark.unit
@pytest.mark.parametrize(
    "field,value",
    [
        ("jwt_secret_key", "CHANGE_ME"),
        ("jwt_secret_key", "too-short"),
        ("ticket_signing_secret", "CHANGE_ME"),
        ("database_url", "postgresql+psycopg://event_app:CHANGE_ME@localhost:5432/event_booking"),
    ],
)
def test_placeholder_or_weak_secrets_are_rejected(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        Settings(**_valid_env(**{field: value}))


@pytest.mark.unit
@pytest.mark.parametrize(
    "field,value",
    [
        ("access_token_expire_minutes", 0),
        ("refresh_token_expire_days", -1),
        ("media_max_upload_bytes", 0),
        ("db_pool_size", 0),
        ("db_pool_timeout_seconds", 0),
        ("app_env", "production-unknown"),
        ("frontend_origin", "not-a-url"),
        ("log_level", "INVALID"),
    ],
)
def test_invalid_bounds_and_enums_are_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        Settings(**_valid_env(**{field: value}))


@pytest.mark.unit
def test_secrets_are_masked_in_string_representation() -> None:
    jwt_secret = "super-secret-jwt-value-" + ("x" * 32)
    smtp_password = "super-secret-smtp-password"
    settings = Settings(
        **_valid_env(
            jwt_secret_key=jwt_secret,
            smtp_password=smtp_password,
        )
    )

    serialized = f"{settings!r} {settings!s}"
    assert jwt_secret not in serialized
    assert smtp_password not in serialized


@pytest.mark.unit
def test_external_smtp_requires_tls_and_credentials_when_enabled() -> None:
    with pytest.raises(ValidationError):
        Settings(
            **_valid_env(
                email_enabled=True,
                email_backend="smtp",
                smtp_host="smtp.gmail.com",
                smtp_port=587,
                smtp_security="none",
            )
        )

    with pytest.raises(ValidationError):
        Settings(
            **_valid_env(
                email_enabled=True,
                email_backend="smtp",
                smtp_host="smtp.gmail.com",
                smtp_port=587,
                smtp_security="starttls",
                smtp_username="",
                smtp_password="",
            )
        )


@pytest.mark.unit
def test_local_smtp_capture_allows_no_credentials() -> None:
    settings = Settings(
        **_valid_env(
            email_enabled=True,
            email_backend="smtp",
            smtp_host="127.0.0.1",
            smtp_port=1025,
            smtp_security="none",
        )
    )

    assert settings.smtp_host == "127.0.0.1"
    assert settings.smtp_port == 1025
    assert isinstance(settings.media_root, Path)


@pytest.mark.unit
@pytest.mark.parametrize(
    "overrides",
    [
        {"cors_allowed_origins": []},
        {"cors_allowed_origins": ["*"]},
        {"ticket_currency": "IN1"},
        {"session_max_age_days": 5, "refresh_token_expire_days": 10},
        {"email_enabled": True, "email_backend": "smtp", "smtp_host": "   "},
    ],
)
def test_config_rejects_invalid_cors_currency_session_and_smtp_host_combinations(
    overrides: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        Settings(**_valid_env(**overrides))
