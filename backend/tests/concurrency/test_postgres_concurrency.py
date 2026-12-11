"""Multi-session PostgreSQL concurrency tests using barrier synchronization.

AI-assisted test specification reviewed against Part 3 Sections 4 and 5 (CON-001..CON-005).
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.constants import UserRole
from app.core.request_context import UtcClock
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.exceptions.domain import (
    BookingAlreadyCancelledError,
    ConcurrencyConflictError,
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


@requires_postgres
@pytest.mark.concurrency
def test_row_level_locking_isolates_unrelated_events_and_recovers_after_rollback() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=8, max_overflow=4)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="RowLock Admin",
                email=f"rowlock-{uuid4()}@example.com",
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
            event_a = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"LOCKA-{uuid4().hex[:8].upper()}",
                name="Locked Event A",
                description=None,
                venue="Hall A",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=10,
                media_id=None,
            )
            event_b = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"LOCKB-{uuid4().hex[:8].upper()}",
                name="Independent Event B",
                description=None,
                venue="Hall B",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=10,
                media_id=None,
            )
            event_a_id = event_a.id
            event_b_id = event_b.id

        lock_acquired = threading.Event()
        release_lock = threading.Event()

        def hold_lock_and_fail() -> str:
            with session_factory() as s:
                try:
                    with SqlAlchemyUnitOfWork(s):
                        ev_a = SqlAlchemyEventRepository(s).get_for_update(event_a_id)
                        assert ev_a is not None
                        ev_a.seats_available -= 9  # Mutated inside uncommitted tx
                        lock_acquired.set()
                        assert release_lock.wait(timeout=10)
                        raise RuntimeError("Simulated booking worker crash")
                except RuntimeError:
                    return "ROLLED_BACK"
            return "UNEXPECTED"

        def book_contended_event_a() -> int:
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                return svc.create_booking(user_id=admin_id, event_id=event_a_id, tickets=2).tickets

        with ThreadPoolExecutor(max_workers=3) as pool:
            holder_future = pool.submit(hold_lock_and_fail)
            assert lock_acquired.wait(timeout=10)

            # Booking unrelated Event B must succeed immediately without waiting on Event A
            b_started = time.monotonic()
            with session_factory() as s_b:
                booked_b = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s_b),
                    event_repository=SqlAlchemyEventRepository(s_b),
                    booking_repository=SqlAlchemyBookingRepository(s_b),
                    clock=clock,
                    settings=settings,
                ).create_booking(user_id=admin_id, event_id=event_b_id, tickets=3)
            b_elapsed = time.monotonic() - b_started
            assert booked_b.tickets == 3
            assert b_elapsed < 2.0

            # Start waiter on Event A; verify it blocks until lock holder rolls back
            waiter_future = pool.submit(book_contended_event_a)
            time.sleep(0.25)
            assert not waiter_future.done()

            release_lock.set()
            assert holder_future.result(timeout=10) == "ROLLED_BACK"
            assert waiter_future.result(timeout=10) == 2

        with session_factory() as verify_session:
            repo = SqlAlchemyEventRepository(verify_session)
            final_a = repo.get_by_id(event_a_id)
            final_b = repo.get_by_id(event_b_id)
            assert final_a is not None and final_a.seats_available == 8
            assert final_b is not None and final_b.seats_available == 7
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.concurrency
def test_postgres_lock_timeout_and_deadlock_translate_to_concurrency_conflict() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=8, max_overflow=4)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="Deadlock Admin",
                email=f"deadlock-{uuid4()}@example.com",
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
            ev_x = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"DLX-{uuid4().hex[:8].upper()}",
                name="Deadlock X",
                description=None,
                venue="Hall",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=10,
                media_id=None,
            )
            ev_y = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"DLY-{uuid4().hex[:8].upper()}",
                name="Deadlock Y",
                description=None,
                venue="Hall",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=10,
                media_id=None,
            )
            ev_x_id = ev_x.id
            ev_y_id = ev_y.id

        # 1. PostgreSQL lock_timeout (SQLSTATE 55P03) -> ConcurrencyConflictError
        locked = threading.Event()
        release = threading.Event()

        def hold_x() -> None:
            with session_factory() as s, SqlAlchemyUnitOfWork(s):
                assert SqlAlchemyEventRepository(s).get_for_update(ev_x_id) is not None
                locked.set()
                release.wait(timeout=10)

        with ThreadPoolExecutor(max_workers=2) as pool:
            holder = pool.submit(hold_x)
            assert locked.wait(timeout=10)
            try:
                with (
                    session_factory() as waiter_s,
                    pytest.raises(ConcurrencyConflictError),
                    SqlAlchemyUnitOfWork(waiter_s),
                ):
                        waiter_s.execute(text("SET LOCAL lock_timeout = '100ms'"))
                        SqlAlchemyEventRepository(waiter_s).get_for_update(ev_x_id)
            finally:
                release.set()
                holder.result(timeout=10)

        # 2. True PostgreSQL AB/BA deadlock (SQLSTATE 40P01) -> victim gets ConcurrencyConflictError
        ab_barrier = threading.Barrier(2)

        def lock_two_events(first_id: UUID, second_id: UUID) -> str:
            with session_factory() as s:
                try:
                    with SqlAlchemyUnitOfWork(s):
                        repo = SqlAlchemyEventRepository(s)
                        assert repo.get_for_update(first_id) is not None
                        ab_barrier.wait(timeout=10)
                        assert repo.get_for_update(second_id) is not None
                    return "COMMITTED"
                except ConcurrencyConflictError:
                    return "CONCURRENCY_CONFLICT"

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_xy = pool.submit(lock_two_events, ev_x_id, ev_y_id)
            f_yx = pool.submit(lock_two_events, ev_y_id, ev_x_id)
            outcomes = [f_xy.result(timeout=15), f_yx.result(timeout=15)]

        assert outcomes.count("COMMITTED") == 1
        assert outcomes.count("CONCURRENCY_CONFLICT") == 1
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.concurrency
def test_10_cancellations_concurrent_price_bump_and_mixed_storm_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True, pool_size=16, max_overflow=10)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as setup_session:
            admin = User(
                id=uuid4(),
                name="Mixed Storm Admin",
                email=f"mixed-storm-{uuid4()}@example.com",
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
            bk_svc = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(setup_session),
                event_repository=SqlAlchemyEventRepository(setup_session),
                booking_repository=SqlAlchemyBookingRepository(setup_session),
                clock=clock,
                settings=settings,
            )

            # Event 1: 10 simultaneous cancellations of one 4-ticket booking
            cancel_event = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"C10-{uuid4().hex[:8].upper()}",
                name="Cancel Storm Event",
                description=None,
                venue="Arena",
                category="sports",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("300.00"),
                seats_available=10,
                media_id=None,
            )
            target_booking = bk_svc.create_booking(
                user_id=admin_id, event_id=cancel_event.id, tickets=4
            )
            cancel_event_id = cancel_event.id
            target_booking_id = target_booking.id

            # Event 2: Concurrent price update (500 -> 850) vs 4 bookings + mixed storm later
            price_event = ev_svc.create_event(
                admin_id=admin_id,
                event_code=f"PRC-{uuid4().hex[:8].upper()}",
                name="Price Bump Race Event",
                description=None,
                venue="Hall",
                category="concert",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("500.00"),
                seats_available=20,
                media_id=None,
            )
            price_event_id = price_event.id
            price_event_code = price_event.event_code
            price_event_dt = price_event.event_datetime

            # Seed 2 cancellable bookings for mixed storm on price_event (4 seats booked, 16 left)
            storm_cancel_a = bk_svc.create_booking(
                user_id=admin_id, event_id=price_event_id, tickets=2
            ).id
            storm_cancel_b = bk_svc.create_booking(
                user_id=admin_id, event_id=price_event_id, tickets=2
            ).id

        # 1. 10 simultaneous cancellations -> exact 1 success, 9 duplicate-cancel 409s
        c10_barrier = threading.Barrier(10)

        def cancel_once() -> str:
            c10_barrier.wait(timeout=15)
            with session_factory() as s:
                svc = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                )
                try:
                    svc.cancel_booking(booking_id=target_booking_id, user_id=admin_id)
                    return "CANCELLED"
                except BookingAlreadyCancelledError:
                    return "ALREADY_CANCELLED"

        with ThreadPoolExecutor(max_workers=10) as pool:
            cancel_futures = [pool.submit(cancel_once) for _ in range(10)]
            c10_outcomes = [f.result(timeout=20) for f in cancel_futures]

        assert c10_outcomes.count("CANCELLED") == 1
        assert c10_outcomes.count("ALREADY_CANCELLED") == 9

        with session_factory() as verify_s:
            ev1 = SqlAlchemyEventRepository(verify_s).get_by_id(cancel_event_id)
            assert ev1 is not None
            assert ev1.seats_available == 10
            assert ev1.total_capacity == 10

        # 2. Mixed storm: price bump (500->850) + 5 bookings + 2 cancels + 2 add_seats(+5)
        mixed_barrier = threading.Barrier(10)

        def bump_price() -> str:
            mixed_barrier.wait(timeout=15)
            with session_factory() as s:
                EventService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    media_repository=SqlAlchemyMediaRepository(s),
                    clock=clock,
                    settings=settings,
                ).update_event(
                    event_id=price_event_id,
                    event_code=price_event_code,
                    name="Price Bump Race Event",
                    description=None,
                    venue="Hall",
                    category="concert",
                    event_datetime=price_event_dt,
                    ticket_price=Decimal("850.00"),
                    media_id=None,
                )
                return "PRICE_UPDATED"

        def storm_add_seats() -> str:
            mixed_barrier.wait(timeout=15)
            with session_factory() as s:
                EventService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    media_repository=SqlAlchemyMediaRepository(s),
                    clock=clock,
                    settings=settings,
                ).add_seats(event_id=price_event_id, seats=5)
                return "SEATS_ADDED"

        def storm_book_2() -> Decimal:
            mixed_barrier.wait(timeout=15)
            with session_factory() as s:
                b = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                ).create_booking(user_id=admin_id, event_id=price_event_id, tickets=2)
                return b.unit_price

        def storm_cancel_seed(b_id: UUID) -> str:
            mixed_barrier.wait(timeout=15)
            with session_factory() as s:
                BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(s),
                    event_repository=SqlAlchemyEventRepository(s),
                    booking_repository=SqlAlchemyBookingRepository(s),
                    clock=clock,
                    settings=settings,
                ).cancel_booking(booking_id=b_id, user_id=admin_id)
                return "CANCELLED"

        with ThreadPoolExecutor(max_workers=10) as pool:
            futs = [
                pool.submit(bump_price),
                pool.submit(storm_add_seats),
                pool.submit(storm_add_seats),
                pool.submit(storm_cancel_seed, storm_cancel_a),
                pool.submit(storm_cancel_seed, storm_cancel_b),
                *[pool.submit(storm_book_2) for _ in range(5)],
            ]
            storm_results = [f.result(timeout=20) for f in futs]

        unit_prices = [r for r in storm_results if isinstance(r, Decimal)]
        assert len(unit_prices) == 5
        assert all(price in {Decimal("500.00"), Decimal("850.00")} for price in unit_prices)

        with session_factory() as audit_s:
            ev2 = SqlAlchemyEventRepository(audit_s).get_by_id(price_event_id)
            assert ev2 is not None
            assert ev2.total_capacity == 30  # 20 initial + 5 + 5
            confirmed_sum = int(
                audit_s.execute(
                    select(func.coalesce(func.sum(Booking.tickets), 0)).where(
                        Booking.event_id == price_event_id,
                        Booking.status == "confirmed",
                    )
                ).scalar_one()
            )
            assert confirmed_sum == 10  # 5 bookings * 2 tickets (both seed bookings cancelled)
            assert ev2.seats_available == ev2.total_capacity - confirmed_sum
    finally:
        engine.dispose()
