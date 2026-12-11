"""API contract, OpenAPI schema, HTTP protocol, and header-tampering security tests.

AI-assisted test specification reviewed against Part 3 Sections 2/3/9 and Part 6 Section 3.
"""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies.authentication import get_auth_service
from app.api.dependencies.services import get_event_service
from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.factory import create_app
from app.modules.auth.service import AuthService
from app.modules.events.service import EventService
from app.modules.users.models import User
from tests.factories.fakes import (
    FakeClock,
    FakeEventRepository,
    FakeMediaRepository,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    build_test_settings,
)


@pytest.mark.api
def test_openapi_contract_exposes_all_mandatory_and_supporting_routes() -> None:
    app = create_app(settings=build_test_settings(), database_health_check=lambda: True)
    with TestClient(app) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    spec = response.json()
    paths: dict[str, dict[str, object]] = spec["paths"]

    expected_methods: dict[str, set[str]] = {
        "/api/auth/register": {"post"},
        "/api/auth/login": {"post"},
        "/api/auth/me": {"get"},
        "/api/auth/refresh": {"post"},
        "/api/auth/logout": {"post"},
        "/api/events": {"get", "post"},
        "/api/events/search": {"get"},
        "/api/events/{event_id}": {"get", "put", "delete"},
        "/api/events/{event_id}/image": {"delete"},
        "/api/events/{event_id}/add-seats": {"post"},
        "/api/events/{event_id}/book": {"post"},
        "/api/admin/events": {"get"},
        "/api/bookings/me": {"get"},
        "/api/bookings/{booking_id}": {"get"},
        "/api/bookings/{booking_id}/cancel": {"post"},
        "/api/bookings/{booking_id}/ticket": {"get"},
        "/api/tickets/verify": {"post"},
        "/api/uploads/event-images": {"post"},
        "/api/media/events/{media_id}/{variant}": {"get"},
        "/api/health/live": {"get"},
        "/api/health/ready": {"get"},
    }

    for path, methods in expected_methods.items():
        assert path in paths, f"Missing expected OpenAPI route: {path}"
        actual_methods = {m.lower() for m in paths[path]}
        assert methods.issubset(actual_methods), f"Method mismatch on {path}: {actual_methods}"

    # Verify protected operations declare Bearer auth whereas public registration/login do not
    assert "security" not in paths["/api/auth/register"]["post"]
    assert "security" not in paths["/api/auth/login"]["post"]
    assert "security" in paths["/api/events"]["get"]
    assert "security" in paths["/api/bookings/me"]["get"]


@pytest.mark.api
@pytest.mark.security
def test_protocol_errors_request_id_propagation_and_role_header_spoofing() -> None:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    auth_service = AuthService(
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        session_repository=session_repo,
        password_hasher=Argon2PasswordHasher(),
        token_provider=tokens,
        clock=clock,
        settings=settings,
    )

    customer_id = uuid4()
    user_repo.add(
        User(
            id=customer_id,
            name="Customer One",
            email="customer-one@example.com",
            password_hash="stub",
            role=UserRole.USER.value,
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    customer_token = tokens.create_access_token(user_id=customer_id, role=UserRole.USER.value)

    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    event_service = EventService(
        unit_of_work_factory=lambda: uow,
        event_repository=FakeEventRepository(),
        media_repository=FakeMediaRepository(),
        clock=clock,
        settings=settings,
    )
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_event_service] = lambda: event_service

    with TestClient(app) as client:
        # 405 Method Not Allowed returns standardized ErrorResponse envelope
        # and server-assigned UUID X-Request-ID (ignoring spoofed client headers)
        wrong_method = client.delete(
            "/api/auth/login",
            headers={"X-Request-ID": "spoofed-client-id"},
        )
        assert wrong_method.status_code == 405
        server_req_id = wrong_method.headers["X-Request-ID"]
        assert server_req_id != "spoofed-client-id"
        assert wrong_method.json()["success"] is False
        assert wrong_method.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
        assert wrong_method.json()["error"]["request_id"] == server_req_id

        # Malformed JSON triggers safe 422 validation failure
        bad_json = client.post(
            "/api/auth/login",
            content=b'{"email": ',
            headers={"Content-Type": "application/json"},
        )
        assert bad_json.status_code == 422
        assert bad_json.json()["success"] is False
        assert bad_json.json()["error"]["code"] == "REQUEST_VALIDATION_FAILED"

        # Malformed UUID path triggers 422 without hitting DB
        bad_uuid = client.get(
            "/api/events/not-a-valid-uuid",
            headers={"Authorization": f"Bearer {customer_token}"},
        )
        assert bad_uuid.status_code == 422
        assert bad_uuid.json()["error"]["code"] == "REQUEST_VALIDATION_FAILED"

        # Unauthenticated requests with forged role headers are rejected with 401
        unauth_spoof = client.get(
            "/api/admin/events",
            headers={"X-Role": "admin", "X-User-Role": "admin", "X-User-Id": str(uuid4())},
        )
        assert unauth_spoof.status_code == 401
        assert unauth_spoof.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

        # Customer JWT + forged role headers are still rejected with 403
        user_spoof = client.get(
            "/api/admin/events",
            headers={
                "Authorization": f"Bearer {customer_token}",
                "X-Role": "admin",
                "X-User-Role": "admin",
            },
        )
        assert user_spoof.status_code == 403
        assert user_spoof.json()["error"]["code"] == "FORBIDDEN"

        not_found_route = client.get("/api/does-not-exist")
        assert not_found_route.status_code == 404
        assert not_found_route.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
