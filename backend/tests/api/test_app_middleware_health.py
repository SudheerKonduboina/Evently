"""API tests for application factory, middleware, error handlers, and health probes.

AI-assisted test specification reviewed against Part 3 Sections 9 and 10.
"""

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings
from app.factory import create_app


def _test_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+psycopg://event_test:strong-test-pass@localhost:5432/event_booking_test",
        "jwt_secret_key": "a" * 48,
        "ticket_signing_secret": "b" * 48,
        "frontend_origin": "http://localhost:5173",
        "frontend_base_url": "http://localhost:5173",
        "cors_allowed_origins": ["http://localhost:5173"],
        "request_max_json_bytes": 512,
    }
    base.update(overrides)
    return Settings(**base)


def test_liveness_and_readiness_health_endpoints() -> None:
    app = create_app(settings=_test_settings(), database_health_check=lambda: True)
    with TestClient(app) as client:
        live = client.get("/api/health/live")
        ready = client.get("/api/health/ready")

    assert live.status_code == 200
    assert live.json() == {"status": "alive"}
    assert "X-Request-ID" in live.headers
    assert live.headers["X-Content-Type-Options"] == "nosniff"
    assert live.headers["X-Frame-Options"] == "DENY"
    assert live.headers["Referrer-Policy"] == "no-referrer"

    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "checks": {"database": "available"}}


def test_readiness_returns_503_while_liveness_stays_200_on_db_outage() -> None:
    app = create_app(settings=_test_settings(), database_health_check=lambda: False)
    with TestClient(app) as client:
        live = client.get("/api/health/live")
        ready = client.get("/api/health/ready")

    assert live.status_code == 200
    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "checks": {"database": "unavailable"}}


def test_unexpected_exception_returns_safe_500_without_secrets_or_tracebacks() -> None:
    app = create_app(settings=_test_settings(), database_health_check=lambda: True)
    test_router = APIRouter()

    @test_router.get("/__test_boom")
    def _boom() -> None:
        raise RuntimeError("secret-db-password-leak")

    app.include_router(test_router)

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/__test_boom")

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "secret-db-password-leak" not in response.text
    assert "Traceback" not in response.text


def test_validation_error_never_echoes_submitted_password() -> None:
    app = create_app(settings=_test_settings(), database_health_check=lambda: True)
    test_router = APIRouter()

    class _Payload(BaseModel):
        model_config = ConfigDict(extra="forbid")
        password: str = Field(min_length=15)

    @test_router.post("/__test_validate")
    def _validate(payload: _Payload) -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(test_router)

    secret_pw = "shortpw123"
    with TestClient(app) as client:
        response = client.post("/__test_validate", json={"password": secret_pw})

    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "REQUEST_VALIDATION_FAILED"
    assert secret_pw not in response.text


def test_cors_and_oversized_json_request_handling() -> None:
    app = create_app(settings=_test_settings(), database_health_check=lambda: True)
    with TestClient(app) as client:
        allowed = client.options(
            "/api/health/live",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        disallowed = client.options(
            "/api/health/live",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        oversized = client.post(
            "/api/health/live",
            content=b"x" * 1024,
            headers={
                "Origin": "http://localhost:5173",
                "Content-Type": "application/json",
            },
        )

    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert disallowed.headers.get("access-control-allow-origin") is None
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert oversized.headers.get("access-control-allow-origin") == "http://localhost:5173"


@pytest.mark.api
def test_streaming_request_without_content_length_and_invalid_header_trigger_413() -> None:
    app = create_app(settings=_test_settings(), database_health_check=lambda: True)

    def _chunked_stream():
        yield b"x" * 300
        yield b"y" * 300

    with TestClient(app) as client:
        bad_len = client.post(
            "/api/auth/login",
            content=b"{}",
            headers={"Content-Length": "not-a-number", "Content-Type": "application/json"},
        )
        assert bad_len.status_code == 413
        assert bad_len.json()["error"]["code"] == "FILE_TOO_LARGE"

        streamed = client.post(
            "/api/auth/login",
            content=_chunked_stream(),
            headers={"Content-Type": "application/json"},
        )
        assert streamed.status_code == 413
        assert streamed.json()["error"]["code"] == "FILE_TOO_LARGE"
