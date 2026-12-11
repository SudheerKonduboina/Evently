"""Multi-session PostgreSQL concurrency tests using barrier synchronization.

AI-assisted test specification reviewed against Part 3 Sections 4 and 5 (CON-001..CON-005).
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.core.constants import UserRole
from app.core.request_context import UtcClock
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.exceptions.domain import (
    BookingAlreadyCancelledError,
    DuplicateEventCodeError,
    EmailAlreadyExistsError,
    EventHasActiveBookingsError,
    EventNotFoundError,
    InsufficientSeatsError,
)
from app.modules.auth.repository import SqlAlchemyRefreshSessionRepository
from app.modules.auth.service import AuthService
from app.modules.bookings.models import Booking
from app.modules.bookings.repository import SqlAlchemyBookingRepository
from app.modules.bookings.service import BookingService
from app.modules.events.repository import SqlAlchemyEventRepository
from app.modules.events.service import EventService
from app.modules.media.repository import SqlAlchemyMediaRepository
from app.modules.users.models import User
from app.modules.users.repository import SqlAlchemyUserRepository
from tests.factories.fakes import build_test_settings
from tests.integration.test_postgres_integration import _LIVE_DB_URL, requires_postgres


@requires_postgres
@pytest.mark.concurrency
def test_concurrent_bookings_and_cancellations_preserve_inventory_invariant() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=6)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="Conc Admin",
                email=f"conc-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(setup_session):
                setup_session.add(admin)

            event_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(setup_session),
                event_repository=SqlAlchemyEventRepository(setup_session),
                media_repository=SqlAlchemyMediaRepository(setup_session),
                clock=clock,
                settings=settings,
            )
            event = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"CONC-{uuid4().hex[:8].upper()}",
                name="Contended Event",
                description=None,
                venue="Arena",
                category="sports",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=5,
                media_id=None,
            )

        booking_barrier = threading.Barrier(2)

        def attempt_booking() -> str:
            booking_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    b = svc.create_booking(user_id=admin.id, event_id=event.id, tickets=4)
                    return f"OK:{b.id}"
                except InsufficientSeatsError:
                    return "INSUFFICIENT"

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(attempt_booking)
            f2 = pool.submit(attempt_booking)
            outcomes = [f1.result(timeout=15), f2.result(timeout=15)]

        ok_ids = [item.split(":")[1] for item in outcomes if item.startswith("OK:")]
        assert len(ok_ids) == 1
        assert outcomes.count("INSUFFICIENT") == 1

        with session_factory() as verify_session:
            refreshed = SqlAlchemyEventRepository(verify_session).get_by_id(event.id)
            assert refreshed is not None
            assert refreshed.seats_available == 1

        # Concurrent double cancellation must restore seats exactly once
        cancel_barrier = threading.Barrier(2)
        target_booking_id = ok_ids[0]

        def attempt_cancel() -> str:
            from uuid import UUID

            cancel_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    svc.cancel_booking(booking_id=UUID(target_booking_id), user_id=admin.id)
                    return "CANCELLED"
                except BookingAlreadyCancelledError:
                    return "ALREADY_CANCELLED"

        with ThreadPoolExecutor(max_workers=2) as pool:
            c1 = pool.submit(attempt_cancel)
            c2 = pool.submit(attempt_cancel)
            cancel_outcomes = [c1.result(timeout=15), c2.result(timeout=15)]

        assert cancel_outcomes.count("CANCELLED") == 1
        assert cancel_outcomes.count("ALREADY_CANCELLED") == 1

        with session_factory() as final_session:
            final_event = SqlAlchemyEventRepository(final_session).get_by_id(event.id)
            assert final_event is not None
            assert final_event.seats_available == 5
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.concurrency
def test_concurrent_add_seats_and_booking_preserve_inventory_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=6)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="AddSeats Admin",
                email=f"add-conc-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(setup_session):
                setup_session.add(admin)

            event_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(setup_session),
                event_repository=SqlAlchemyEventRepository(setup_session),
                media_repository=SqlAlchemyMediaRepository(setup_session),
                clock=clock,
                settings=settings,
            )
            event = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"ADDSEAT-{uuid4().hex[:8].upper()}",
                name="Concurrent AddSeats Event",
                description=None,
                venue="Hall A",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("400.00"),
                seats_available=10,
                media_id=None,
            )

        barrier = threading.Barrier(2)

        def run_add_seats() -> int:
            barrier.wait(timeout=10)
            with session_factory() as s:
                svc = EventService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    media_repository=SqlAlchemyMediaRepository(s),
                    clock=clock,
                    settings=settings,
                )
                return svc.add_seats(event_id=event.id, seats=5).seats_available

        def run_book() -> int:
            barrier.wait(timeout=10)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                return svc.create_booking(user_id=admin.id, event_id=event.id, tickets=4).tickets

        with ThreadPoolExecutor(max_workers=2) as pool:
            add_fut = pool.submit(run_add_seats)
            book_fut = pool.submit(run_book)
            add_fut.result(timeout=15)
            assert book_fut.result(timeout=15) == 4

        with session_factory() as verify_session:
            final_event = SqlAlchemyEventRepository(verify_session).get_by_id(event.id)
            assert final_event is not None
            assert final_event.total_capacity == 15
            assert final_event.seats_available == 11
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.concurrency
def test_concurrent_duplicate_registration_persists_single_user_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=6)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()
    hasher = Argon2PasswordHasher()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    canonical_email = f"conc-reg-{uuid4()}@example.com"
    barrier = threading.Barrier(2)

    try:

        def attempt_register(raw_email: str) -> str:
            barrier.wait(timeout=10)
            with session_factory() as s:
                svc = AuthService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    user_repository=SqlAlchemyUserRepository(s),
                    session_repository=SqlAlchemyRefreshSessionRepository(s),
                    password_hasher=hasher,
                    token_provider=tokens,
                    clock=clock,
                    settings=settings,
                )
                try:
                    user = svc.register(
                        name="Concurrent User",
                        email=raw_email,
                        password="StrongConcurrentPass123!",
                    )
                    return f"OK:{user.id}"
                except EmailAlreadyExistsError:
                    return "DUPLICATE"

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(attempt_register, canonical_email)
            f2 = pool.submit(attempt_register, canonical_email.upper())
            outcomes = [f1.result(timeout=15), f2.result(timeout=15)]

        assert sum(item.startswith("OK:") for item in outcomes) == 1
        assert outcomes.count("DUPLICATE") == 1

        with session_factory() as verify_session:
            count_stmt = select(func.count(User.id)).where(User.email == canonical_email)
            assert int(verify_session.execute(count_stmt).scalar_one()) == 1
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.concurrency
def test_concurrent_duplicate_event_code_add_seats_and_delete_vs_booking_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=6)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="Event Conc Admin",
                email=f"evt-conc-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(setup_session):
                setup_session.add(admin)
            admin_id = admin.id

        # 1. Concurrent duplicate event_code creation must persist exactly once
        shared_code = f"CONCEVT-{uuid4().hex[:8].upper()}"
        dup_barrier = threading.Barrier(2)

        def create_with_code(code: str) -> str:
            dup_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = EventService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    media_repository=SqlAlchemyMediaRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    ev = svc.create_event(
                        admin_id=admin_id,
                        event_code=code,
                        name="Contended Code Event",
                        description=None,
                        venue="Main Hall",
                        category="conference",
                        event_datetime=clock.now() + timedelta(days=5),
                        ticket_price=Decimal("750.00"),
                        seats_available=100,
                        media_id=None,
                    )
                    return f"OK:{ev.id}"
                except DuplicateEventCodeError:
                    return "DUPLICATE_CODE"

        with ThreadPoolExecutor(max_workers=2) as pool:
            d1 = pool.submit(create_with_code, shared_code)
            d2 = pool.submit(create_with_code, shared_code.lower())
            dup_outcomes = [d1.result(timeout=15), d2.result(timeout=15)]

        created_ids = [item.split(":")[1] for item in dup_outcomes if item.startswith("OK:")]
        assert len(created_ids) == 1
        assert dup_outcomes.count("DUPLICATE_CODE") == 1

        from uuid import UUID

        primary_id = UUID(created_ids[0])

        # 2. Concurrent add_seats (+20 and +30) preserves both additions (100 -> 150)
        add_barrier = threading.Barrier(2)

        def concurrent_add(amount: int) -> int:
            add_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = EventService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    media_repository=SqlAlchemyMediaRepository(s),
                    clock=clock,
                    settings=settings,
                )
                return svc.add_seats(event_id=primary_id, seats=amount).seats_available

        with ThreadPoolExecutor(max_workers=2) as pool:
            a1 = pool.submit(concurrent_add, 20)
            a2 = pool.submit(concurrent_add, 30)
            a1.result(timeout=15)
            a2.result(timeout=15)

        with session_factory() as verify_session:
            ev = SqlAlchemyEventRepository(verify_session).get_by_id(primary_id)
            assert ev is not None
            assert ev.total_capacity == 150
            assert ev.seats_available == 150

        # 3. Concurrent delete vs booking never leaves a confirmed booking on a deleted event
        with session_factory() as s:
            raced_ev = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                event_repository=SqlAlchemyEventRepository(s),
                media_repository=SqlAlchemyMediaRepository(s),
                clock=clock,
                settings=settings,
            ).create_event(
                admin_id=admin_id,
                event_code=f"DELRACE-{uuid4().hex[:8].upper()}",
                name="Delete vs Book Race",
                description=None,
                venue="Room X",
                category="workshop",
                event_datetime=clock.now() + timedelta(days=3),
                ticket_price=Decimal("300.00"),
                seats_available=5,
                media_id=None,
            )
            raced_id = raced_ev.id

        race_barrier = threading.Barrier(2)

        def race_delete() -> str:
            race_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = EventService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    media_repository=SqlAlchemyMediaRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    svc.delete_event(raced_id)
                    return "DELETED"
                except EventHasActiveBookingsError:
                    return "BLOCKED_BY_BOOKING"

        def race_book() -> str:
            race_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    svc.create_booking(user_id=admin_id, event_id=raced_id, tickets=1)
                    return "BOOKED"
                except EventNotFoundError:
                    return "EVENT_DELETED"

        with ThreadPoolExecutor(max_workers=2) as pool:
            del_f = pool.submit(race_delete)
            book_f = pool.submit(race_book)
            del_res = del_f.result(timeout=15)
            book_res = book_f.result(timeout=15)

        assert (del_res == "DELETED" and book_res == "EVENT_DELETED") or (
            del_res == "BLOCKED_BY_BOOKING" and book_res == "BOOKED"
        )
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.concurrency
def test_high_concurrency_20_bookings_for_10_seats_and_cancel_vs_new_booking_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=15, max_overflow=10)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="Storm Admin",
                email=f"storm-admin-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(setup_session):
                setup_session.add(admin)
            admin_id = admin.id

            ev_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(setup_session),
                event_repository=SqlAlchemyEventRepository(setup_session),
                media_repository=SqlAlchemyMediaRepository(setup_session),
                clock=clock,
                settings=settings,
            )
            storm_event = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"STORM-{uuid4().hex[:8].upper()}",
                name="20-Thread Booking Storm",
                description=None,
                venue="Concurrency Arena",
                category="sports",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("400.00"),
                seats_available=10,
                media_id=None,
            )
            storm_event_id = storm_event.id

            race_event = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"CRACE-{uuid4().hex[:8].upper()}",
                name="Cancel vs New Book",
                description=None,
                venue="Hall Z",
                category="concert",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=5,
                media_id=None,
            )
            race_event_id = race_event.id

            full_booking = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(setup_session),
                event_repository=SqlAlchemyEventRepository(setup_session),
                booking_repository=SqlAlchemyBookingRepository(setup_session),
                clock=clock,
                settings=settings,
            ).create_booking(user_id=admin_id, event_id=race_event_id, tickets=5)
            full_booking_id = full_booking.id

        # 1. CON-B003: 20 independent PostgreSQL sessions race for 10 seats (1 ticket each)
        storm_barrier = threading.Barrier(20)

        def storm_book() -> tuple[str, str | None, str | None]:
            storm_barrier.wait(timeout=15)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    b = svc.create_booking(user_id=admin_id, event_id=storm_event_id, tickets=1)
                    return ("OK", str(b.id), b.booking_reference)
                except InsufficientSeatsError:
                    return ("FULL", None, None)

        with ThreadPoolExecutor(max_workers=20) as pool:
            futs = [pool.submit(storm_book) for _ in range(20)]
            results = [f.result(timeout=30) for f in futs]

        succeeded = [r for r in results if r[0] == "OK"]
        rejected = [r for r in results if r[0] == "FULL"]
        assert len(succeeded) == 10
        assert len(rejected) == 10
        assert len({r[1] for r in succeeded}) == 10
        assert len({r[2] for r in succeeded}) == 10

        with session_factory() as verify_session:
            ev = SqlAlchemyEventRepository(verify_session).get_by_id(storm_event_id)
            assert ev is not None
            assert ev.seats_available == 0
            assert ev.total_capacity == 10
            conf_count = verify_session.execute(
                select(func.count(Booking.id)).where(
                    Booking.event_id == storm_event_id,
                    Booking.status == "confirmed",
                )
            ).scalar_one()
            assert int(conf_count) == 10

        # 2. CON-B010: Cancel 5 tickets concurrently with new 3-ticket booking on 0-seat event
        swap_barrier = threading.Barrier(2)

        def swap_cancel() -> str:
            swap_barrier.wait(timeout=10)
            with session_factory() as s:
                BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                ).cancel_booking(booking_id=full_booking_id, user_id=admin_id)
                return "CANCELLED"

        def swap_book() -> str:
            swap_barrier.wait(timeout=10)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    svc.create_booking(user_id=admin_id, event_id=race_event_id, tickets=3)
                    return "BOOKED"
                except InsufficientSeatsError:
                    return "INSUFFICIENT"

        with ThreadPoolExecutor(max_workers=2) as pool:
            cf = pool.submit(swap_cancel)
            bf = pool.submit(swap_book)
            assert cf.result(timeout=15) == "CANCELLED"
            book_outcome = bf.result(timeout=15)

        with session_factory() as final_session:
            final_ev = SqlAlchemyEventRepository(final_session).get_by_id(race_event_id)
            assert final_ev is not None
            if book_outcome == "BOOKED":
                assert final_ev.seats_available == 2
            else:
                assert book_outcome == "INSUFFICIENT"
                assert final_ev.seats_available == 5
    finally:
        engine.dispose()
