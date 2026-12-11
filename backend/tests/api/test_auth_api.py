"""API and security boundary tests for /api/auth/* endpoints.

AI-assisted test specification reviewed against Part 3 Sections 2, 3, and 9.
"""

import logging

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies.authentication import get_auth_service
from app.core.constants import DEFAULT_REFRESH_COOKIE_NAME, UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.factory import create_app
from app.modules.auth.service import AuthService
from tests.factories.fakes import (
    FakeClock,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    build_test_settings,
)


def _create_auth_test_client() -> tuple[TestClient, FakeClock, FakeUserRepository]:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    hasher = Argon2PasswordHasher()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    auth_service = AuthService(
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        session_repository=session_repo,
        password_hasher=hasher,
        token_provider=tokens,
        clock=clock,
        settings=settings,
    )
    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    return TestClient(app), clock, user_repo


@pytest.mark.api
@pytest.mark.security
def test_registration_rejects_admin_mass_assignment_and_never_exposes_password_hash() -> None:
    client, _, _ = _create_auth_test_client()
    with client:
        malicious = client.post(
            "/api/auth/register",
            json={
                "name": "Mallory",
                "email": "mallory@example.com",
                "password": "ExamplePassword123!",
                "role": "admin",
                "is_admin": True,
            },
        )
        assert malicious.status_code == 422

        valid = client.post(
            "/api/auth/register",
            json={
                "name": "Alice",
                "email": "alice@example.com",
                "password": "ExamplePassword123!",
            },
        )
        assert valid.status_code == 201
        body = valid.json()
        assert body["success"] is True
        assert body["data"]["role"] == UserRole.USER.value
        assert "password_hash" not in body["data"]
        assert "ExamplePassword123!" not in valid.text


@pytest.mark.api
@pytest.mark.security
def test_login_sets_httponly_refresh_cookie_and_excludes_password_from_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, _, _ = _create_auth_test_client()
    secret_pw = "UniqueLoginPassword123!"
    with client, caplog.at_level(logging.INFO):
        client.post(
            "/api/auth/register",
            json={"name": "Bob", "email": "bob@example.com", "password": secret_pw},
        )
        login_res = client.post(
            "/api/auth/login",
            json={"email": "bob@example.com", "password": secret_pw},
        )

    assert login_res.status_code == 200
    data = login_res.json()["data"]
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == UserRole.USER.value
    set_cookie = login_res.headers.get("set-cookie", "")
    assert DEFAULT_REFRESH_COOKIE_NAME in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie.lower().replace("samesite=lax", "SameSite=lax")
    assert secret_pw not in caplog.text


@pytest.mark.api
@pytest.mark.security
def test_me_refresh_csrf_and_logout_flow() -> None:
    client, _, _ = _create_auth_test_client()
    with client:
        client.post(
            "/api/auth/register",
            json={
                "name": "Cara",
                "email": "cara@example.com",
                "password": "CaraSecurePassword123!",
            },
        )
        login_res = client.post(
            "/api/auth/login",
            json={"email": "cara@example.com", "password": "CaraSecurePassword123!"},
        )
        access_token = login_res.json()["data"]["access_token"]

        unauth_me = client.get("/api/auth/me")
        assert unauth_me.status_code == 401

        me_res = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert me_res.status_code == 200
        assert me_res.json()["data"]["email"] == "cara@example.com"

        # Disallowed cross-origin refresh must fail CSRF origin validation
        csrf_blocked = client.post(
            "/api/auth/refresh",
            headers={"Origin": "https://evil.example.com"},
        )
        assert csrf_blocked.status_code == 403

        # Valid same-origin refresh succeeds and rotates token
        refreshed = client.post(
            "/api/auth/refresh",
            headers={"Origin": "http://localhost:5173"},
        )
        assert refreshed.status_code == 200
        assert refreshed.json()["data"]["access_token"] != ""

        logout_res = client.post(
            "/api/auth/logout",
            headers={"Origin": "http://localhost:5173"},
        )
        assert logout_res.status_code == 200

        after_logout = client.post(
            "/api/auth/refresh",
            headers={"Origin": "http://localhost:5173"},
        )
        assert after_logout.status_code == 401


@pytest.mark.api
@pytest.mark.security
def test_login_rate_limiting_returns_429_with_retry_after() -> None:
    client, _, _ = _create_auth_test_client()
    with client:
        for _ in range(5):
            res = client.post(
                "/api/auth/login",
                json={"email": "nobody@example.com", "password": "WrongPassword123!"},
            )
            assert res.status_code == 401

        throttled = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword123!"},
        )
        assert throttled.status_code == 429
        assert throttled.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert int(throttled.headers["Retry-After"]) >= 1


@pytest.mark.api
@pytest.mark.security
def test_refresh_csrf_validates_referer_when_origin_absent() -> None:
    client, _, _ = _create_auth_test_client()
    with client:
        client.post(
            "/api/auth/register",
            json={
                "name": "Dana",
                "email": "dana@example.com",
                "password": "DanaSecurePassword123!",
            },
        )
        client.post(
            "/api/auth/login",
            json={"email": "dana@example.com", "password": "DanaSecurePassword123!"},
        )

        # Untrusted cross-site Referer without Origin must fail CSRF check
        bad_referer = client.post(
            "/api/auth/refresh",
            headers={"Referer": "https://evil.example/attack"},
        )
        assert bad_referer.status_code == 403

        # Trusted same-origin Referer without Origin succeeds cleanly
        good_referer = client.post(
            "/api/auth/refresh",
            headers={"Referer": "http://localhost:5173/bookings"},
        )
        assert good_referer.status_code == 200
