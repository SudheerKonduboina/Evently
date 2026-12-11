"""API and RBAC tests for /api/events/* endpoints.

AI-assisted test specification reviewed against Part 3 Sections 2 and 4.
"""

from datetime import timedelta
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


def _setup_events_client() -> tuple[TestClient, str, str, FakeClock]:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository()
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
    event_service = EventService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        media_repository=media_repo,
        clock=clock,
        settings=settings,
    )

    admin_id = uuid4()
    user_repo.add(
        User(
            id=admin_id,
            name="Admin",
            email="admin@example.com",
            password_hash="stub",
            role=UserRole.ADMIN.value,
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    customer_id = uuid4()
    user_repo.add(
        User(
            id=customer_id,
            name="Customer",
            email="customer@example.com",
            password_hash="stub",
            role=UserRole.USER.value,
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )

    admin_token = tokens.create_access_token(user_id=admin_id, role=UserRole.ADMIN.value)
    customer_token = tokens.create_access_token(user_id=customer_id, role=UserRole.USER.value)

    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_event_service] = lambda: event_service
    return TestClient(app), admin_token, customer_token, clock


@pytest.mark.api
@pytest.mark.security
def test_event_crud_rbac_search_and_add_seats_endpoints() -> None:
    client, admin_token, customer_token, clock = _setup_events_client()
    future_iso = (clock.now() + timedelta(days=10)).isoformat()
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    user_headers = {"Authorization": f"Bearer {customer_token}"}

    with client:
        # Guest & standard user rejected on creation
        assert client.post("/api/events", json={}).status_code == 401
        forbidden = client.post(
            "/api/events",
            headers=user_headers,
            json={
                "event_code": "USER-EVT-1",
                "name": "Blocked",
                "venue": "Venue",
                "category": "conference",
                "event_datetime": future_iso,
                "ticket_price": "100.00",
                "seats_available": 10,
            },
        )
        assert forbidden.status_code == 403

        # Admin creates event
        created = client.post(
            "/api/events",
            headers=admin_headers,
            json={
                "event_code": "TECH-2027-001",
                "name": "Technology Innovation Summit",
                "description": "Conf",
                "venue": "Hyderabad Convention Centre",
                "category": "conference",
                "event_datetime": future_iso,
                "ticket_price": "1499.00",
                "seats_available": 100,
            },
        )
        assert created.status_code == 201
        event_id = created.json()["data"]["id"]

        # Duplicate event code -> 409
        dup = client.post(
            "/api/events",
            headers=admin_headers,
            json={
                "event_code": "tech-2027-001",
                "name": "Duplicate",
                "venue": "Venue",
                "category": "conference",
                "event_datetime": future_iso,
                "ticket_price": "500.00",
                "seats_available": 10,
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "EVENT_CODE_ALREADY_EXISTS"

        # Upcoming & search (/api/events/search must match static route, not /{id})
        listed = client.get("/api/events", headers=user_headers)
        assert listed.status_code == 200
        assert listed.json()["meta"]["total_items"] == 1

        searched = client.get(
            "/api/events/search?name=summit&min_price=1000&max_price=2000",
            headers=user_headers,
        )
        assert searched.status_code == 200
        assert len(searched.json()["data"]) == 1

        sqli = client.get(
            "/api/events/search?name=' OR 1=1 --",
            headers=user_headers,
        )
        assert sqli.status_code == 200
        assert sqli.json()["data"] == []

        detail = client.get(f"/api/events/{event_id}", headers=user_headers)
        assert detail.status_code == 200
        assert detail.json()["data"]["is_bookable"] is True

        # Strict add-seats validation rejects boolean, float, zero, negative, string
        for bad_seats in [0, -5, 2.5, True, "50"]:
            bad_res = client.post(
                f"/api/events/{event_id}/add-seats",
                headers=admin_headers,
                json={"seats": bad_seats},
            )
            assert bad_res.status_code == 422

        added = client.post(
            f"/api/events/{event_id}/add-seats",
            headers=admin_headers,
            json={"seats": 50},
        )
        assert added.status_code == 200
        assert added.json()["data"]["seats_available"] == 150

        deleted = client.delete(f"/api/events/{event_id}", headers=admin_headers)
        assert deleted.status_code == 204
        assert deleted.content == b""
