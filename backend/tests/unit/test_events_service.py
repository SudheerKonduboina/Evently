"""Unit tests for EventService validation, search, lifecycle, deletion, and seat additions.

AI-assisted test specification reviewed against Part 3 Section 4.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.exceptions.domain import (
    DuplicateEventCodeError,
    EventHasActiveBookingsError,
    EventNotFoundError,
    MediaNotFoundError,
    ValidationDomainError,
)
from app.modules.events.service import EventService, normalize_event_code
from tests.factories.fakes import (
    FakeClock,
    FakeEventRepository,
    FakeMediaRepository,
    FakeUnitOfWork,
    build_test_settings,
)


def _build_event_service() -> tuple[
    EventService,
    FakeEventRepository,
    FakeMediaRepository,
    FakeUnitOfWork,
    FakeClock,
]:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository()
    service = EventService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        media_repository=media_repo,
        clock=clock,
        settings=settings,
    )
    return service, event_repo, media_repo, uow, clock


@pytest.mark.unit
def test_event_code_normalization_and_validation() -> None:
    assert normalize_event_code("  evt-2027_001 ") == "EVT-2027_001"

    for bad in ["", "   ", "bad code!", "a" * 51]:
        with pytest.raises(ValidationDomainError):
            normalize_event_code(bad)


@pytest.mark.unit
def test_create_event_initializes_capacity_enforces_uniqueness_and_checks_media() -> None:
    service, _, _, _, clock = _build_event_service()
    admin_id = uuid4()
    future = clock.now() + timedelta(days=10)

    created = service.create_event(
        admin_id=admin_id,
        event_code="  tech-2027-001 ",
        name="Tech Summit",
        description="Annual conference",
        venue="Hyderabad Convention Centre",
        category="conference",
        event_datetime=future,
        ticket_price=Decimal("1499.00"),
        seats_available=250,
        media_id=None,
    )
    assert created.event_code == "TECH-2027-001"
    assert created.total_capacity == 250
    assert created.seats_available == 250

    with pytest.raises(DuplicateEventCodeError):
        service.create_event(
            admin_id=admin_id,
            event_code="TECH-2027-001",
            name="Duplicate",
            description=None,
            venue="Elsewhere",
            category="conference",
            event_datetime=future,
            ticket_price=Decimal("100.00"),
            seats_available=10,
            media_id=None,
        )

    with pytest.raises(ValidationDomainError):
        service.create_event(
            admin_id=admin_id,
            event_code="PAST-001",
            name="Past Event",
            description=None,
            venue="Venue",
            category="conference",
            event_datetime=clock.now() - timedelta(minutes=1),
            ticket_price=Decimal("100.00"),
            seats_available=10,
            media_id=None,
        )

    with pytest.raises(MediaNotFoundError):
        service.create_event(
            admin_id=admin_id,
            event_code="BAD-MEDIA-001",
            name="Bad Media",
            description=None,
            venue="Venue",
            category="conference",
            event_datetime=future,
            ticket_price=Decimal("100.00"),
            seats_available=10,
            media_id=uuid4(),
        )


@pytest.mark.unit
def test_upcoming_listing_includes_sold_out_and_excludes_past_or_deleted() -> None:
    service, event_repo, _, _, clock = _build_event_service()
    admin_id = uuid4()

    open_evt = service.create_event(
        admin_id=admin_id,
        event_code="OPEN-01",
        name="Open Event",
        description=None,
        venue="Hall A",
        category="concert",
        event_datetime=clock.now() + timedelta(days=2),
        ticket_price=Decimal("500.00"),
        seats_available=10,
        media_id=None,
    )
    sold_out_evt = service.create_event(
        admin_id=admin_id,
        event_code="SOLD-01",
        name="Sold Out Event",
        description=None,
        venue="Hall B",
        category="concert",
        event_datetime=clock.now() + timedelta(days=3),
        ticket_price=Decimal("0.00"),
        seats_available=0,
        media_id=None,
    )
    deleted_evt = service.create_event(
        admin_id=admin_id,
        event_code="DEL-01",
        name="Deleted Event",
        description=None,
        venue="Hall C",
        category="concert",
        event_datetime=clock.now() + timedelta(days=4),
        ticket_price=Decimal("200.00"),
        seats_available=5,
        media_id=None,
    )
    service.delete_event(deleted_evt.id)

    # Advance past open_evt start time? No, keep both open & sold_out in future, check statuses
    events, total = service.list_upcoming(page=1, page_size=12)
    assert total == 2
    assert [e.id for e in events] == [open_evt.id, sold_out_evt.id]
    assert service.compute_lifecycle_status(open_evt) == ("upcoming", True)
    assert service.compute_lifecycle_status(sold_out_evt) == ("sold_out", False)

    # At exact start time, open_evt is no longer upcoming or bookable
    clock.advance(days=2)
    events_after, total_after = service.list_upcoming(page=1, page_size=12)
    assert total_after == 1
    assert events_after[0].id == sold_out_evt.id
    assert service.compute_lifecycle_status(open_evt) == ("started", False)


@pytest.mark.unit
def test_search_combines_filters_and_validates_ranges() -> None:
    service, _, _, _, clock = _build_event_service()
    admin_id = uuid4()
    base_time = clock.now()

    service.create_event(
        admin_id=admin_id,
        event_code="CONF-1",
        name="Technology Innovation Summit",
        description=None,
        venue="Hyderabad Convention Centre",
        category="conference",
        event_datetime=base_time + timedelta(days=5),
        ticket_price=Decimal("1499.00"),
        seats_available=100,
        media_id=None,
    )
    service.create_event(
        admin_id=admin_id,
        event_code="MUS-1",
        name="Indie Music Night",
        description=None,
        venue="Mumbai Arena",
        category="concert",
        event_datetime=base_time + timedelta(days=15),
        ticket_price=Decimal("499.00"),
        seats_available=50,
        media_id=None,
    )

    found, total = service.search_events(
        name="innovation",
        venue="hyderabad",
        category="conference",
        min_price=Decimal("500.00"),
        max_price=Decimal("2000.00"),
    )
    assert total == 1
    assert found[0].event_code == "CONF-1"

    with pytest.raises(ValidationDomainError):
        service.search_events(min_price=Decimal("2000.00"), max_price=Decimal("500.00"))

    with pytest.raises(ValidationDomainError):
        service.search_events(
            date_from=(base_time + timedelta(days=10)).date(),
            date_to=(base_time + timedelta(days=2)).date(),
        )


@pytest.mark.unit
def test_update_delete_and_add_seats_preserve_invariants() -> None:
    service, event_repo, _, _, clock = _build_event_service()
    admin_id = uuid4()

    first = service.create_event(
        admin_id=admin_id,
        event_code="EVT-1",
        name="Event One",
        description=None,
        venue="Venue 1",
        category="sports",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("500.00"),
        seats_available=0,
        media_id=None,
    )
    second = service.create_event(
        admin_id=admin_id,
        event_code="EVT-2",
        name="Event Two",
        description=None,
        venue="Venue 2",
        category="sports",
        event_datetime=clock.now() + timedelta(days=6),
        ticket_price=Decimal("600.00"),
        seats_available=20,
        media_id=None,
    )

    # Retaining own code works; colliding with another fails
    updated = service.update_event(
        event_id=first.id,
        event_code="evt-1",
        name="Event One Updated",
        description="Desc",
        venue="Venue 1",
        category="sports",
        event_datetime=clock.now() + timedelta(days=7),
        ticket_price=Decimal("800.00"),
        media_id=None,
    )
    assert updated.name == "Event One Updated"
    assert updated.seats_available == 0

    with pytest.raises(DuplicateEventCodeError):
        service.update_event(
            event_id=first.id,
            event_code="EVT-2",
            name="Collide",
            description=None,
            venue="Venue 1",
            category="sports",
            event_datetime=clock.now() + timedelta(days=7),
            ticket_price=Decimal("800.00"),
            media_id=None,
        )

    # Adding seats to sold-out event restores bookability
    added_event = service.add_seats(event_id=first.id, seats=25)
    assert added_event.total_capacity == 25
    assert added_event.seats_available == 25
    assert service.compute_lifecycle_status(added_event) == ("upcoming", True)

    # Deleting event with active bookings returns conflict; without bookings soft-deletes
    event_repo.confirmed_counts[first.id] = 1
    with pytest.raises(EventHasActiveBookingsError):
        service.delete_event(first.id)

    service.delete_event(second.id)
    with pytest.raises(EventNotFoundError):
        service.get_event(second.id)
    assert isinstance(clock.now(), datetime)


@pytest.mark.unit
def test_event_service_validation_boundaries_and_missing_targets() -> None:
    service, _, _, _, clock = _build_event_service()
    admin_id = uuid4()
    future = clock.now() + timedelta(days=5)

    with pytest.raises(ValidationDomainError):
        service.create_event(
            admin_id=admin_id,
            event_code="CAT-01",
            name="Bad Category",
            description=None,
            venue="Hall",
            category="opera",
            event_datetime=future,
            ticket_price=Decimal("100.00"),
            seats_available=10,
            media_id=None,
        )
    with pytest.raises(ValidationDomainError):
        service.create_event(
            admin_id=admin_id,
            event_code="NEG-PRICE",
            name="Negative Price",
            description=None,
            venue="Hall",
            category="conference",
            event_datetime=future,
            ticket_price=Decimal("-1.00"),
            seats_available=10,
            media_id=None,
        )
    with pytest.raises(ValidationDomainError):
        service.create_event(
            admin_id=admin_id,
            event_code="NEG-SEATS",
            name="Negative Seats",
            description=None,
            venue="Hall",
            category="conference",
            event_datetime=future,
            ticket_price=Decimal("100.00"),
            seats_available=-1,
            media_id=None,
        )

    event = service.create_event(
        admin_id=admin_id,
        event_code="BOUND-01",
        name="Bound Event",
        description=None,
        venue="Hall",
        category="conference",
        event_datetime=future,
        ticket_price=Decimal("250.00"),
        seats_available=10,
        media_id=None,
    )

    for bad_search in [
        {"min_price": Decimal("-1.00")},
        {"max_price": Decimal("-1.00")},
        {"min_price": Decimal("500.00"), "max_price": Decimal("100.00")},
        {"page": 0},
        {"page_size": 500},
    ]:
        with pytest.raises(ValidationDomainError):
            service.search_events(**bad_search)  # type: ignore[arg-type]

    # Same-instant datetime search bounds + missing target operations
    matched, total = service.search_events(date_from=future, date_to=future)
    assert total == 1
    assert matched[0].id == event.id

    with pytest.raises(EventNotFoundError):
        service.update_event(
            event_id=uuid4(),
            event_code="BOUND-01",
            name="Missing",
            description=None,
            venue="Hall",
            category="conference",
            event_datetime=future,
            ticket_price=Decimal("100.00"),
            media_id=None,
        )
    with pytest.raises(MediaNotFoundError):
        service.update_event(
            event_id=event.id,
            event_code="BOUND-01",
            name="Bound Event",
            description=None,
            venue="Hall",
            category="conference",
            event_datetime=future,
            ticket_price=Decimal("100.00"),
            media_id=uuid4(),
        )
    with pytest.raises(EventNotFoundError):
        service.delete_event(uuid4())
    with pytest.raises(ValidationDomainError):
        service.add_seats(event_id=event.id, seats=0)
    with pytest.raises(EventNotFoundError):
        service.add_seats(event_id=uuid4(), seats=5)

    service.delete_event(event.id)
    assert service.compute_lifecycle_status(event) == ("deleted", False)
