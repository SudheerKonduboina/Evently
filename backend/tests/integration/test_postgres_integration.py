"""PostgreSQL integration and Alembic migration tests (executed when TEST_DATABASE_URL is live).

AI-assisted test specification reviewed against Part 3 Sections 4, 5, and 10.
"""

import os
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.constants import UserRole
from app.core.request_context import UtcClock
from app.core.security.password_hasher import Argon2PasswordHasher
from app.database.engine import check_database_connectivity
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.exceptions.domain import DuplicateEventCodeError, InsufficientSeatsError
from app.modules.bookings.repository import SqlAlchemyBookingRepository
from app.modules.bookings.service import BookingService
from app.modules.events.repository import SqlAlchemyEventRepository
from app.modules.events.service import EventService
from app.modules.media.repository import SqlAlchemyMediaRepository
from app.modules.users.models import User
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
