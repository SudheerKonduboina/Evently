"""Unit tests for BookingService, historical pricing, cancellation, and idempotency.

AI-assisted test specification reviewed against Part 3 Section 5.
"""

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.constants import BookingStatus
from app.exceptions.domain import (
    BookingAlreadyCancelledError,
    BookingNotFoundError,
    CancellationNotAllowedError,
    EventAlreadyStartedError,
    EventNotFoundError,
    IdempotencyConflictError,
    InsufficientSeatsError,
    ValidationDomainError,
)
from app.modules.bookings.service import BookingService, calculate_booking_total
from app.modules.events.models import Event
from tests.factories.fakes import (
    FakeBookingRepository,
    FakeClock,
    FakeEventRepository,
    FakeUnitOfWork,
    build_test_settings,
)


def _make_booking_setup() -> tuple[
    BookingService,
    FakeEventRepository,
    FakeBookingRepository,
    FakeUnitOfWork,
    FakeClock,
    Event,
]:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    event_repo = FakeEventRepository()
    booking_repo = FakeBookingRepository()
    service = BookingService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        booking_repository=booking_repo,
        clock=clock,
        settings=settings,
    )
    event = Event(
        id=uuid4(),
        event_code="SUMMIT-2027",
        name="Tech Summit",
        description="Conference",
        venue="Convention Centre",
        category="conference",
        event_datetime=clock.now() + timedelta(days=10),
        ticket_price=Decimal("1499.00"),
        total_capacity=100,
        seats_available=10,
        media_id=None,
        created_by=uuid4(),
        created_at=clock.now(),
        updated_at=clock.now(),
        deleted_at=None,
    )
    event_repo.add(event)
    return service, event_repo, booking_repo, uow, clock, event


@pytest.mark.unit
def test_calculate_booking_total_uses_exact_decimal_arithmetic() -> None:
    assert calculate_booking_total(Decimal("19.99"), 3) == Decimal("59.97")
    assert calculate_booking_total(Decimal("0.00"), 5) == Decimal("0.00")


@pytest.mark.unit
def test_create_booking_deducts_seats_and_preserves_historical_price() -> None:
    service, event_repo, _, _, _, event = _make_booking_setup()
    user_id = uuid4()

    booking = service.create_booking(user_id=user_id, event_id=event.id, tickets=3)
    assert booking.booking_reference.startswith("BKG-")
    assert booking.unit_price == Decimal("1499.00")
    assert booking.total_price == Decimal("4497.00")
    assert booking.status == BookingStatus.CONFIRMED.value
    assert event_repo.get_by_id(event.id).seats_available == 7

    # Price update later must not alter existing booking's price
    event.ticket_price = Decimal("2000.00")
    second_booking = service.create_booking(user_id=user_id, event_id=event.id, tickets=2)
    assert second_booking.total_price == Decimal("4000.00")
    assert booking.total_price == Decimal("4497.00")


@pytest.mark.unit
def test_insufficient_seats_and_started_event_leave_inventory_unchanged() -> None:
    service, event_repo, booking_repo, _, clock, event = _make_booking_setup()
    user_id = uuid4()

    with pytest.raises(InsufficientSeatsError):
        service.create_booking(user_id=user_id, event_id=event.id, tickets=11)
    assert event_repo.get_by_id(event.id).seats_available == 10
    assert len(booking_repo.bookings_by_id) == 0

    # At exact start time, booking is rejected
    clock.advance(days=10)
    with pytest.raises(EventAlreadyStartedError):
        service.create_booking(user_id=user_id, event_id=event.id, tickets=1)
    assert event_repo.get_by_id(event.id).seats_available == 10


@pytest.mark.unit
def test_cancel_booking_enforces_ownership_pre_start_and_prevents_double_cancellation() -> None:
    service, event_repo, _, _, clock, event = _make_booking_setup()
    owner_id = uuid4()
    other_id = uuid4()

    booking = service.create_booking(user_id=owner_id, event_id=event.id, tickets=4)
    assert event_repo.get_by_id(event.id).seats_available == 6

    with pytest.raises(BookingNotFoundError):
        service.cancel_booking(booking_id=booking.id, user_id=other_id)
    assert event_repo.get_by_id(event.id).seats_available == 6

    cancelled = service.cancel_booking(booking_id=booking.id, user_id=owner_id)
    assert cancelled.status == BookingStatus.CANCELLED.value
    assert cancelled.cancelled_at is not None
    assert event_repo.get_by_id(event.id).seats_available == 10
    assert cancelled.total_price == Decimal("5996.00")

    with pytest.raises(BookingAlreadyCancelledError):
        service.cancel_booking(booking_id=booking.id, user_id=owner_id)
    assert event_repo.get_by_id(event.id).seats_available == 10

    # New booking cannot be cancelled at/after event start time
    late_booking = service.create_booking(user_id=owner_id, event_id=event.id, tickets=2)
    clock.advance(days=10)
    with pytest.raises(CancellationNotAllowedError):
        service.cancel_booking(booking_id=late_booking.id, user_id=owner_id)


@pytest.mark.unit
def test_idempotency_key_returns_original_booking_and_rejects_mismatched_payload() -> None:
    service, event_repo, _, _, _, event = _make_booking_setup()
    user_id = uuid4()

    first = service.create_booking(
        user_id=user_id,
        event_id=event.id,
        tickets=2,
        idempotency_key="retry-key-001",
    )
    retried = service.create_booking(
        user_id=user_id,
        event_id=event.id,
        tickets=2,
        idempotency_key="retry-key-001",
    )
    assert retried.id == first.id
    assert event_repo.get_by_id(event.id).seats_available == 8

    with pytest.raises(IdempotencyConflictError):
        service.create_booking(
            user_id=user_id,
            event_id=event.id,
            tickets=3,
            idempotency_key="retry-key-001",
        )
    assert event_repo.get_by_id(event.id).seats_available == 8


@pytest.mark.unit
def test_booking_service_exact_inventory_boundaries_and_my_bookings_views() -> None:
    service, event_repo, _, _, clock, event = _make_booking_setup()
    owner_id = uuid4()
    other_id = uuid4()

    with pytest.raises(ValidationDomainError):
        service.create_booking(user_id=owner_id, event_id=event.id, tickets=0)
    with pytest.raises(EventNotFoundError):
        service.create_booking(user_id=owner_id, event_id=uuid4(), tickets=1)

    # Exact inventory boundary: booking all 10 available seats leaves 0 remaining
    full_booking = service.create_booking(
        user_id=owner_id,
        event_id=event.id,
        tickets=10,
        idempotency_key="exact-inv-key",
    )
    assert event_repo.get_by_id(event.id).seats_available == 0

    # Expired idempotency key does not replay after 25 hours (next request rejects on 0 seats)
    clock.advance(hours=25)
    with pytest.raises(InsufficientSeatsError):
        service.create_booking(
            user_id=owner_id,
            event_id=event.id,
            tickets=1,
            idempotency_key="exact-inv-key",
        )

    view = service.get_my_booking(booking_id=full_booking.id, user_id=owner_id)
    assert view.can_cancel is True
    assert view.can_download_ticket is True
    assert view.event_has_started is False

    with pytest.raises(BookingNotFoundError):
        service.get_my_booking(booking_id=full_booking.id, user_id=other_id)

    views, total = service.list_my_bookings(user_id=owner_id, status="confirmed", sort_order="asc")
    assert total == 1
    assert views[0].booking.id == full_booking.id

    with pytest.raises(ValidationDomainError):
        service.list_my_bookings(user_id=owner_id, page=0)
    with pytest.raises(ValidationDomainError):
        service.list_my_bookings(user_id=owner_id, status="pending")
    with pytest.raises(ValidationDomainError):
        service.list_my_bookings(user_id=owner_id, sort_order="random")

    # Unknown booking cancel returns BookingNotFoundError cleanly
    with pytest.raises(BookingNotFoundError):
        service.cancel_booking(booking_id=uuid4(), user_id=owner_id)
