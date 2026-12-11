"""API and authorization tests for /api/events/{id}/book and /api/bookings/* endpoints.

AI-assisted test specification reviewed against Part 3 Sections 2 and 5.
"""

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies.authentication import get_auth_service
from app.api.dependencies.services import get_booking_service, get_event_service
from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.factory import create_app
from app.modules.auth.service import AuthService
from app.modules.bookings.service import BookingService
from app.modules.events.models import Event
from app.modules.events.service import EventService
from app.modules.users.models import User
from tests.factories.fakes import (
    FakeBookingRepository,
    FakeClock,
    FakeEventRepository,
    FakeMediaRepository,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    build_test_settings,
)


def _setup_booking_api() -> tuple[TestClient, str, str, str, Event]:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository()
    booking_repo = FakeBookingRepository()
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
    booking_service = BookingService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        booking_repository=booking_repo,
        clock=clock,
        settings=settings,
    )

    alice_id, bob_id, admin_id = uuid4(), uuid4(), uuid4()
    for uid, name, email, role in [
        (alice_id, "Alice", "alice@example.com", UserRole.USER.value),
        (bob_id, "Bob", "bob@example.com", UserRole.USER.value),
        (admin_id, "Admin", "admin@example.com", UserRole.ADMIN.value),
    ]:
        user_repo.add(
            User(
                id=uid,
                name=name,
                email=email,
                password_hash="stub",
                role=role,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
        )

    event = Event(
        id=uuid4(),
        event_code="LIVE-2027-01",
        name="Live Summit",
        description=None,
        venue="Arena",
        category="conference",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("500.00"),
        total_capacity=50,
        seats_available=5,
        media_id=None,
        created_by=admin_id,
        created_at=clock.now(),
        updated_at=clock.now(),
        deleted_at=None,
    )
    event_repo.add(event)

    alice_token = tokens.create_access_token(user_id=alice_id, role=UserRole.USER.value)
    bob_token = tokens.create_access_token(user_id=bob_id, role=UserRole.USER.value)
    admin_token = tokens.create_access_token(user_id=admin_id, role=UserRole.ADMIN.value)

    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_event_service] = lambda: event_service
    app.dependency_overrides[get_booking_service] = lambda: booking_service

    return TestClient(app), alice_token, bob_token, admin_token, event


@pytest.mark.api
@pytest.mark.security
def test_booking_lifecycle_idor_protection_and_strict_quantity_validation() -> None:
    client, alice_token, bob_token, admin_token, event = _setup_booking_api()
    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    with client:
        for bad_qty in [0, -1, 1.5, True, "2", None]:
            res = client.post(
                f"/api/events/{event.id}/book",
                headers=alice_headers,
                json={"tickets": bad_qty},
            )
            assert res.status_code == 422

        # Reject mass assignment
        tampered = client.post(
            f"/api/events/{event.id}/book",
            headers=alice_headers,
            json={"tickets": 2, "unit_price": "0.01", "user_id": str(uuid4())},
        )
        assert tampered.status_code == 422

        # Insufficient seats -> 409
        too_many = client.post(
            f"/api/events/{event.id}/book",
            headers=alice_headers,
            json={"tickets": 6},
        )
        assert too_many.status_code == 409
        assert too_many.json()["error"]["code"] == "INSUFFICIENT_SEATS"

        # Valid booking
        booked = client.post(
            f"/api/events/{event.id}/book",
            headers={**alice_headers, "Idempotency-Key": "alice-req-1"},
            json={"tickets": 3},
        )
        assert booked.status_code == 201
        booking_data = booked.json()["data"]
        booking_id = booking_data["id"]
        assert booking_data["total_price"] == "1500.00"

        # Another user and even Admin cannot view or cancel Alice's booking (404 IDOR protection)
        assert client.get(f"/api/bookings/{booking_id}", headers=bob_headers).status_code == 404
        assert client.get(f"/api/bookings/{booking_id}", headers=admin_headers).status_code == 404
        assert (
            client.post(f"/api/bookings/{booking_id}/cancel", headers=bob_headers).status_code
            == 404
        )
        assert (
            client.post(f"/api/bookings/{booking_id}/cancel", headers=admin_headers).status_code
            == 404
        )

        # My bookings shows Alice's booking
        my_list = client.get("/api/bookings/me", headers=alice_headers)
        assert my_list.status_code == 200
        assert my_list.json()["meta"]["total_items"] == 1
        assert my_list.json()["data"][0]["can_cancel"] is True

        # Owner cancels booking and double-cancel fails
        cancelled = client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_headers)
        assert cancelled.status_code == 200
        assert cancelled.json()["data"]["tickets_restored"] == 3
        assert cancelled.json()["data"]["status"] == "cancelled"

        second_cancel = client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_headers)
        assert second_cancel.status_code == 409
        assert second_cancel.json()["error"]["code"] == "BOOKING_ALREADY_CANCELLED"
