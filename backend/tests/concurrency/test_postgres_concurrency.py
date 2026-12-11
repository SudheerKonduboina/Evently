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
    EmailAlreadyExistsError,
    InsufficientSeatsError,
)
from app.modules.auth.repository import SqlAlchemyRefreshSessionRepository
from app.modules.auth.service import AuthService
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
