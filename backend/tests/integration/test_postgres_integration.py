"""PostgreSQL integration and Alembic migration tests (executed when TEST_DATABASE_URL is live).

AI-assisted test specification reviewed against Part 3 Sections 4, 5, and 10.
"""

import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy import event as sa_event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.constants import UserRole
from app.core.request_context import UtcClock
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.database.engine import check_database_connectivity
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.exceptions.domain import (
    BookingNotFoundError,
    CancellationNotAllowedError,
    DuplicateEventCodeError,
    EventAlreadyStartedError,
    EventHasActiveBookingsError,
    EventNotFoundError,
    InsufficientSeatsError,
    InvalidCredentialsError,
    InvalidTokenError,
)
from app.modules.auth.repository import SqlAlchemyRefreshSessionRepository
from app.modules.auth.service import AuthService
from app.modules.bookings.models import Booking
from app.modules.bookings.repository import SqlAlchemyBookingRepository
from app.modules.bookings.service import BookingService
from app.modules.events.models import Event
from app.modules.events.repository import SqlAlchemyEventRepository
from app.modules.events.service import EventService
from app.modules.media.repository import SqlAlchemyMediaRepository
from app.modules.users.models import User
from app.modules.users.repository import SqlAlchemyUserRepository
from tests.factories.fakes import build_test_settings


def _get_live_test_db_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url or "CHANGE_ME" in url:
        return None
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return url
    except Exception:
        return None
    finally:
        engine.dispose()


_LIVE_DB_URL = _get_live_test_db_url()
requires_postgres = pytest.mark.skipif(
    _LIVE_DB_URL is None,
    reason="PostgreSQL test database (TEST_DATABASE_URL) is not running or configured locally.",
)


@requires_postgres
@pytest.mark.integration
def test_alembic_migrations_and_postgresql_constraints_and_rollback() -> None:
    assert _LIVE_DB_URL is not None
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", _LIVE_DB_URL)
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        assert check_database_connectivity(engine, timeout_seconds=3) is True
        with session_factory() as session:
            admin = User(
                id=uuid4(),
                name="PG Admin",
                email=f"pg-admin-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(session):
                session.add(admin)

            event_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                clock=clock,
                settings=settings,
            )
            booking_svc = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                booking_repository=SqlAlchemyBookingRepository(session),
                clock=clock,
                settings=settings,
            )

            code = f"PG-{uuid4().hex[:8].upper()}"
            event = event_svc.create_event(
                admin_id=admin.id,
                event_code=code,
                name="PG Summit",
                description="Integration",
                venue="PG Hall",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("999.00"),
                seats_available=4,
                media_id=None,
            )
            event_id = event.id

            with pytest.raises(DuplicateEventCodeError):
                event_svc.create_event(
                    admin_id=admin.id,
                    event_code=code.lower(),
                    name="Dup",
                    description=None,
                    venue="PG Hall",
                    category="conference",
                    event_datetime=clock.now() + timedelta(days=5),
                    ticket_price=Decimal("999.00"),
                    seats_available=2,
                    media_id=None,
                )

            with pytest.raises(InsufficientSeatsError):
                booking_svc.create_booking(user_id=admin.id, event_id=event_id, tickets=10)

        with session_factory() as verify_session:
            persisted = SqlAlchemyEventRepository(verify_session).get_by_id(event_id)
            assert persisted is not None
            assert persisted.seats_available == 4
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_refresh_token_rotation_persists_linked_replacement_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    hasher = Argon2PasswordHasher()

    try:
        with session_factory() as session:
            auth_svc = AuthService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                user_repository=SqlAlchemyUserRepository(session),
                session_repository=SqlAlchemyRefreshSessionRepository(session),
                password_hasher=hasher,
                token_provider=tokens,
                clock=clock,
                settings=settings,
            )
            email = f"pg-refresh-{uuid4()}@example.com"
            auth_svc.register(name="Refresh Tester", email=email, password="StrongPassword123!")
            initial = auth_svc.login(email=email, password="StrongPassword123!")
            rotated = auth_svc.refresh(initial.refresh_token)

            assert rotated.access_token
            assert rotated.refresh_token != initial.refresh_token

        with session_factory() as verify_session:
            repo = SqlAlchemyRefreshSessionRepository(verify_session)
            old_row = repo.get_by_token_hash(tokens.hash_refresh_token(initial.refresh_token))
            new_row = repo.get_by_token_hash(tokens.hash_refresh_token(rotated.refresh_token))
            assert old_row is not None
            assert new_row is not None
            assert old_row.revoked_at is not None
            assert old_row.replaced_by_id == new_row.id
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_inventory_lifecycle_historical_pricing_search_and_soft_delete_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()
    hasher = Argon2PasswordHasher()

    try:
        with session_factory() as session:
            admin = User(
                id=uuid4(),
                name="Lifecycle Admin",
                email=f"lifecycle-admin-{uuid4()}@example.com",
                password_hash=hasher.hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            customer_a = User(
                id=uuid4(),
                name="Customer Alpha",
                email=f"cust-a-{uuid4()}@example.com",
                password_hash=hasher.hash("StrongCustomerPass123!"),
                role=UserRole.USER.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            customer_b = User(
                id=uuid4(),
                name="Customer Beta",
                email=f"cust-b-{uuid4()}@example.com",
                password_hash=hasher.hash("StrongCustomerPass123!"),
                role=UserRole.USER.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(session):
                session.add_all([admin, customer_a, customer_b])

            event_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                clock=clock,
                settings=settings,
            )
            booking_svc = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                booking_repository=SqlAlchemyBookingRepository(session),
                clock=clock,
                settings=settings,
            )

            unique_tag = uuid4().hex[:8].upper()
            primary_dt = clock.now() + timedelta(days=10)
            primary_event = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"LIFE-{unique_tag}",
                name=f"Symphony {unique_tag}",
                description="Full-stack Postgres lifecycle event",
                venue=f"Grand Hall {unique_tag}",
                category="concert",
                event_datetime=primary_dt,
                ticket_price=Decimal("1000.00"),
                seats_available=100,
                media_id=None,
            )
            disposable_event = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"DISP-{unique_tag}",
                name=f"Disposable {unique_tag}",
                description=None,
                venue="Room B",
                category="workshop",
                event_datetime=clock.now() + timedelta(days=15),
                ticket_price=Decimal("250.00"),
                seats_available=10,
                media_id=None,
            )

            # Verify PostgreSQL multi-filter search and upcoming/admin listings
            upcoming, upcoming_total = event_svc.list_upcoming(page=1, page_size=20)
            admin_events, admin_total = event_svc.list_admin_events(page=1, page_size=20)
            assert upcoming_total >= 2
            assert admin_total >= 2
            assert len(upcoming) >= 1
            assert len(admin_events) >= 1

            matched, matched_total = event_svc.search_events(
                name=unique_tag,
                venue="Grand Hall",
                category="concert",
                date_from=primary_dt.date(),
                date_to=primary_dt.date(),
                min_price=Decimal("0.00"),
                max_price=Decimal("1500.00"),
                sort_by="ticket_price",
                sort_order="asc",
            )
            assert matched_total == 1
            assert matched[0].id == primary_event.id

            primary_event_id = primary_event.id
            primary_code = primary_event.event_code
            primary_name = primary_event.name
            primary_desc = primary_event.description
            primary_venue = primary_event.venue
            primary_cat = primary_event.category
            disposable_event_id = disposable_event.id
            customer_a_id = customer_a.id
            customer_b_id = customer_b.id

            # Exact Part 5 Section 1 inventory lifecycle:
            # 100 -> -3 -> -5 -> +20 -> cancel 3 = 115 / 120
            booking_a = booking_svc.create_booking(
                user_id=customer_a_id,
                event_id=primary_event_id,
                tickets=3,
                idempotency_key=f"life-a-{unique_tag}",
            )
            assert booking_a.total_price == Decimal("3000.00")
            booking_a_id = booking_a.id

            booking_b = booking_svc.create_booking(
                user_id=customer_b_id,
                event_id=primary_event_id,
                tickets=5,
            )
            assert booking_b.total_price == Decimal("5000.00")
            booking_b_id = booking_b.id

            added_event = event_svc.add_seats(event_id=primary_event_id, seats=20)
            assert added_event.total_capacity == 120
            assert added_event.seats_available == 112

            # Historical pricing check: raise price to 1500.00 without altering existing bookings
            event_svc.update_event(
                event_id=primary_event_id,
                event_code=primary_code,
                name=primary_name,
                description=primary_desc,
                venue=primary_venue,
                category=primary_cat,
                event_datetime=primary_dt,
                ticket_price=Decimal("1500.00"),
                media_id=None,
            )
            new_booking_after_price_bump = booking_svc.create_booking(
                user_id=customer_a_id,
                event_id=primary_event_id,
                tickets=2,
            )
            assert new_booking_after_price_bump.total_price == Decimal("3000.00")

            booking_svc.cancel_booking(
                booking_id=new_booking_after_price_bump.id,
                user_id=customer_a_id,
            )
            booking_svc.cancel_booking(booking_id=booking_a_id, user_id=customer_a_id)

            # Customer B cannot access Customer A's booking
            with pytest.raises(BookingNotFoundError):
                booking_svc.get_my_booking(booking_id=booking_a_id, user_id=customer_b_id)

            # Soft-delete refuses active bookings, permits unused event
            with pytest.raises(EventHasActiveBookingsError):
                event_svc.delete_event(primary_event_id)

            event_svc.delete_event(disposable_event_id)
            with pytest.raises(EventNotFoundError):
                event_svc.get_event(disposable_event_id)

        # Fresh session proves durable PostgreSQL invariants + historical pricing
        with session_factory() as verify_session:
            final_event = SqlAlchemyEventRepository(verify_session).get_by_id(primary_event_id)
            assert final_event is not None
            assert final_event.total_capacity == 120
            assert final_event.seats_available == 115

            booking_repo = SqlAlchemyBookingRepository(verify_session)
            persisted_a = booking_repo.get_by_id_and_owner(booking_a_id, customer_a_id)
            persisted_b = booking_repo.get_by_id_and_owner(booking_b_id, customer_b_id)
            assert persisted_a is not None and persisted_a.status == "cancelled"
            assert persisted_a.total_price == Decimal("3000.00")
            assert persisted_b is not None and persisted_b.status == "confirmed"
            assert persisted_b.total_price == Decimal("5000.00")

            a_views, a_total = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(verify_session),
                event_repository=SqlAlchemyEventRepository(verify_session),
                booking_repository=booking_repo,
                clock=clock,
                settings=settings,
            ).list_my_bookings(user_id=customer_a_id, status="cancelled")
            assert a_total >= 2
            assert any(v.booking.id == booking_a_id for v in a_views)
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_auth_lifecycle_inactive_deactivation_and_role_integrity_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    hasher = Argon2PasswordHasher()
    email = f"pg-auth-{uuid4()}@example.com"

    try:
        with session_factory() as session:
            auth_svc = AuthService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                user_repository=SqlAlchemyUserRepository(session),
                session_repository=SqlAlchemyRefreshSessionRepository(session),
                password_hasher=hasher,
                token_provider=tokens,
                clock=clock,
                settings=settings,
            )
            registered = auth_svc.register(
                name="Auth Lifecycle",
                email=f"  {email.upper()} ",
                password="StrongAuthLifecycle123!",
            )
            assert registered.email == email
            assert registered.role == UserRole.USER.value
            assert registered.password_hash != "StrongAuthLifecycle123!"

            with pytest.raises(InvalidCredentialsError):
                auth_svc.login(email=email, password="WrongPassword12345!")

            login_res = auth_svc.login(email=email, password="StrongAuthLifecycle123!")
            user_id = login_res.user.id

        # Deactivate user in PostgreSQL -> login & refresh must both fail across fresh sessions
        with session_factory() as mod_session:
            db_user = SqlAlchemyUserRepository(mod_session).get_by_id(user_id)
            assert db_user is not None
            with SqlAlchemyUnitOfWork(mod_session):
                db_user.is_active = False

        with session_factory() as check_session:
            auth_check = AuthService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(check_session),
                user_repository=SqlAlchemyUserRepository(check_session),
                session_repository=SqlAlchemyRefreshSessionRepository(check_session),
                password_hasher=hasher,
                token_provider=tokens,
                clock=clock,
                settings=settings,
            )
            with pytest.raises(InvalidCredentialsError):
                auth_check.login(email=email, password="StrongAuthLifecycle123!")
            with pytest.raises(InvalidTokenError):
                auth_check.refresh(login_res.refresh_token)
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_search_wildcard_escaping_and_ist_boundaries_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()
    hasher = Argon2PasswordHasher()
    ist = ZoneInfo("Asia/Kolkata")
    tag = uuid4().hex[:8].upper()

    try:
        with session_factory() as session:
            admin = User(
                id=uuid4(),
                name="Search Admin",
                email=f"search-admin-{uuid4()}@example.com",
                password_hash=hasher.hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(session):
                session.add(admin)

            event_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                clock=clock,
                settings=settings,
            )

            literal_match = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"LIT-{tag}",
                name=f"100% Off VIP {tag}",
                description=None,
                venue=f"Hall_A {tag}",
                category="festival",
                event_datetime=datetime(2030, 3, 15, 0, 5, tzinfo=ist),
                ticket_price=Decimal("499.50"),
                seats_available=25,
                media_id=None,
            )
            decoy_wildcard = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"DEC-{tag}",
                name=f"100X Off Ordinary {tag}",
                description=None,
                venue=f"HallXA {tag}",
                category="festival",
                event_datetime=datetime(2030, 3, 15, 23, 55, tzinfo=ist),
                ticket_price=Decimal("999.00"),
                seats_available=25,
                media_id=None,
            )
            next_day_event = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"NXT-{tag}",
                name=f"Next Day {tag}",
                description=None,
                venue=f"Hall_A {tag}",
                category="festival",
                event_datetime=datetime(2030, 3, 16, 0, 5, tzinfo=ist),
                ticket_price=Decimal("499.50"),
                seats_available=25,
                media_id=None,
            )

            by_percent, total_pct = event_svc.search_events(name=f"100% Off VIP {tag}")
            assert total_pct == 1
            assert by_percent[0].id == literal_match.id

            by_underscore, total_us = event_svc.search_events(
                name=tag,
                venue=f"Hall_A {tag}",
                date_from=date(2030, 3, 15),
                date_to=date(2030, 3, 15),
            )
            assert total_us == 1
            assert by_underscore[0].id == literal_match.id

            same_day_all, same_day_total = event_svc.search_events(
                name=tag,
                date_from=date(2030, 3, 15),
                date_to=date(2030, 3, 15),
            )
            assert same_day_total == 2
            returned_ids = {ev.id for ev in same_day_all}
            assert {literal_match.id, decoy_wildcard.id} == returned_ids
            assert next_day_event.id not in returned_ids

            explain_rows = session.execute(
                text(
                    "EXPLAIN (ANALYZE, BUFFERS) "
                    "SELECT id, name, event_datetime FROM events "
                    "WHERE deleted_at IS NULL AND event_datetime > NOW() "
                    "ORDER BY event_datetime, id LIMIT 12"
                )
            ).fetchall()
            assert any("Execution Time:" in row[0] for row in explain_rows)
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_started_event_boundaries_and_sql_inventory_consistency_audit_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    from tests.factories.fakes import FakeClock

    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    start_instant = datetime(2031, 6, 15, 12, 0, tzinfo=ZoneInfo("UTC"))
    clock = FakeClock(initial=start_instant - timedelta(hours=2))
    hasher = Argon2PasswordHasher()

    try:
        with session_factory() as session:
            admin = User(
                id=uuid4(),
                name="Boundary Admin",
                email=f"boundary-admin-{uuid4()}@example.com",
                password_hash=hasher.hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(session):
                session.add(admin)

            ev_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                clock=clock,
                settings=settings,
            )
            bk_svc = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                booking_repository=SqlAlchemyBookingRepository(session),
                clock=clock,
                settings=settings,
            )
            ev = ev_svc.create_event(
                admin_id=admin.id,
                event_code=f"BND-{uuid4().hex[:8].upper()}",
                name="Exact Boundary Event",
                description=None,
                venue="Time Hall",
                category="conference",
                event_datetime=start_instant,
                ticket_price=Decimal("500.00"),
                seats_available=10,
                media_id=None,
            )
            b = bk_svc.create_booking(user_id=admin.id, event_id=ev.id, tickets=3)
            ev_id = ev.id
            b_id = b.id
            admin_id = admin.id

            # Advance clock to exact start instant: booking & cancellation must both be rejected
            clock.advance(hours=2)
            with pytest.raises(EventAlreadyStartedError):
                bk_svc.create_booking(user_id=admin_id, event_id=ev_id, tickets=1)
            with pytest.raises(CancellationNotAllowedError):
                bk_svc.cancel_booking(booking_id=b_id, user_id=admin_id)

            # Execute exact SQL Inventory Consistency Audit query across entire test DB
            audit_rows = session.execute(
                text(
                    "SELECT e.id, e.total_capacity, e.seats_available, "
                    "COALESCE(SUM(b.tickets) FILTER (WHERE b.status = 'confirmed'), 0) "
                    "AS confirmed_tickets "
                    "FROM events e "
                    "LEFT JOIN bookings b ON b.event_id = e.id "
                    "GROUP BY e.id, e.total_capacity, e.seats_available "
                    "HAVING e.total_capacity <> e.seats_available + "
                    "COALESCE(SUM(b.tickets) FILTER (WHERE b.status = 'confirmed'), 0)"
                )
            ).fetchall()
            assert audit_rows == []
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_postgresql_schema_constraints_decimal_precision_fk_restrict_and_alembic_sync() -> None:
    assert _LIVE_DB_URL is not None
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", _LIVE_DB_URL)
    command.check(alembic_cfg)

    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as session:
            # Fail-closed safety guard: ensure tests strictly target an isolated test database
            db_name = str(session.execute(text("SELECT current_database()")).scalar_one())
            assert "test" in db_name.lower() and db_name != "event_booking"

            admin = User(
                id=uuid4(),
                name="Schema Admin",
                email=f"schema-admin-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("AdminStrongPass123!"),
                role=UserRole.ADMIN.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(session):
                session.add(admin)

            event_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                clock=clock,
                settings=settings,
            )
            booking_svc = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                booking_repository=SqlAlchemyBookingRepository(session),
                clock=clock,
                settings=settings,
            )

            event = event_svc.create_event(
                admin_id=admin.id,
                event_code=f"DEC-{uuid4().hex[:8].upper()}",
                name="Decimal Precision Event",
                description=None,
                venue="Precision Hall",
                category="conference",
                event_datetime=clock.now() + timedelta(days=5),
                ticket_price=Decimal("1234.56"),
                seats_available=10,
                media_id=None,
            )
            booking = booking_svc.create_booking(user_id=admin.id, event_id=event.id, tickets=3)
            assert booking.unit_price == Decimal("1234.56")
            assert booking.total_price == Decimal("3703.68")

            # Raw SQL bypassing services must still fail PostgreSQL CHECK & FK RESTRICT constraints
            constraint_probes = [
                (
                    "UPDATE events SET seats_available = -1 WHERE id = :id",
                    {"id": event.id},
                ),
                (
                    "UPDATE events SET seats_available = total_capacity + 1 WHERE id = :id",
                    {"id": event.id},
                ),
                (
                    "UPDATE events SET ticket_price = -0.01 WHERE id = :id",
                    {"id": event.id},
                ),
                (
                    "UPDATE bookings SET tickets = 0 WHERE id = :id",
                    {"id": booking.id},
                ),
                (
                    "UPDATE bookings SET total_price = 1.00 WHERE id = :id",
                    {"id": booking.id},
                ),
                (
                    "UPDATE bookings SET status = 'cancelled', cancelled_at = NULL WHERE id = :id",
                    {"id": booking.id},
                ),
                (
                    "DELETE FROM events WHERE id = :id",
                    {"id": event.id},
                ),
            ]
            for sql, params in constraint_probes:
                with pytest.raises(IntegrityError):
                    session.execute(text(sql), params)
                    session.flush()
                session.rollback()

            # Confirm none of the rejected probes mutated committed state
            persisted = session.get(Event, event.id)
            persisted_booking = session.get(Booking, booking.id)
            assert persisted is not None and persisted.seats_available == 7
            assert persisted_booking is not None and persisted_booking.total_price == Decimal(
                "3703.68"
            )
    finally:
        engine.dispose()


@requires_postgres
@pytest.mark.integration
def test_booking_listing_avoids_n_plus_one_queries_in_postgres() -> None:
    assert _LIVE_DB_URL is not None
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    settings = build_test_settings(database_url=_LIVE_DB_URL)
    clock = UtcClock()

    try:
        with session_factory() as session:
            user = User(
                id=uuid4(),
                name="NPlusOne Customer",
                email=f"nplusone-{uuid4()}@example.com",
                password_hash=Argon2PasswordHasher().hash("StrongCustomerPass123!"),
                role=UserRole.USER.value,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
            with SqlAlchemyUnitOfWork(session):
                session.add(user)

            ev_svc = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                clock=clock,
                settings=settings,
            )
            bk_svc = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=SqlAlchemyEventRepository(session),
                booking_repository=SqlAlchemyBookingRepository(session),
                clock=clock,
                settings=settings,
            )

            for idx in range(6):
                ev = ev_svc.create_event(
                    admin_id=user.id,
                    event_code=f"NP1-{idx}-{uuid4().hex[:6].upper()}",
                    name=f"Batch Event {idx}",
                    description=None,
                    venue="Hall",
                    category="workshop",
                    event_datetime=clock.now() + timedelta(days=idx + 1),
                    ticket_price=Decimal("100.00"),
                    seats_available=5,
                    media_id=None,
                )
                bk_svc.create_booking(user_id=user.id, event_id=ev.id, tickets=1)

            user_id = user.id

        with session_factory() as query_session:
            executed_statements: list[str] = []

            def _count_sql(
                _conn: object,
                _cursor: object,
                statement: str,
                _parameters: object,
                _context: object,
                _executemany: bool,
            ) -> None:
                executed_statements.append(statement)

            sa_event.listen(engine, "before_cursor_execute", _count_sql)
            try:
                views, total = BookingService(
                    unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(query_session),
                    event_repository=SqlAlchemyEventRepository(query_session),
                    booking_repository=SqlAlchemyBookingRepository(query_session),
                    clock=clock,
                    settings=settings,
                ).list_my_bookings(user_id=user_id, page=1, page_size=20)
            finally:
                sa_event.remove(engine, "before_cursor_execute", _count_sql)

            assert total == 6
            assert len(views) == 6
            # O(1) bounded queries (count + bookings + single IN(...) events batch load)
            assert len(executed_statements) <= 3
    finally:
        engine.dispose()
