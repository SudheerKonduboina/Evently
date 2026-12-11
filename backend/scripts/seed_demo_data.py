"""Idempotent demonstration data seed script using clock-relative future dates."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.config import Settings
from app.core.constants import UserRole
from app.core.request_context import Clock, UtcClock
from app.core.security.password_hasher import Argon2PasswordHasher
from app.database.engine import build_engine
from app.database.session import build_session_factory
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.modules.bookings.repository import SqlAlchemyBookingRepository
from app.modules.bookings.service import BookingService
from app.modules.events.models import Event
from app.modules.events.repository import SqlAlchemyEventRepository
from app.modules.events.service import EventService
from app.modules.media.repository import SqlAlchemyMediaRepository
from app.modules.users.models import User


def seed_demo_data(*, clock: Clock | None = None) -> tuple[int, int]:
    """Seed representative upcoming, sold-out, and past events idempotently."""
    settings = Settings()
    active_clock = clock or UtcClock()
    now = active_clock.now()
    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    hasher = Argon2PasswordHasher()

    created_count = 0
    skipped_count = 0

    try:
        with session_factory() as session:
            admin = session.execute(
                select(User).where(User.role == UserRole.ADMIN.value)
            ).scalar_one_or_none()
            if admin is None:
                raise RuntimeError("Run `python -m scripts.create_admin` before seeding demo data.")

            demo_user = session.execute(
                select(User).where(User.email == "demo.customer@example.com")
            ).scalar_one_or_none()
            if demo_user is None:
                demo_user = User(
                    id=uuid4(),
                    name="Demo Customer",
                    email="demo.customer@example.com",
                    password_hash=hasher.hash("DemoCustomerPassword123!"),
                    role=UserRole.USER.value,
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
                with SqlAlchemyUnitOfWork(session):
                    session.add(demo_user)

            event_repo = SqlAlchemyEventRepository(session)
            media_repo = SqlAlchemyMediaRepository(session)
            booking_repo = SqlAlchemyBookingRepository(session)
            event_service = EventService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=event_repo,
                media_repository=media_repo,
                clock=active_clock,
                settings=settings,
            )
            booking_service = BookingService(
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                event_repository=event_repo,
                booking_repository=booking_repo,
                clock=active_clock,
                settings=settings,
            )

            specs: list[dict[str, object]] = [
                {
                    "event_code": "TECH-001",
                    "name": "Future Technology Summit",
                    "venue": "Hyderabad Convention Centre",
                    "category": "conference",
                    "days": 14,
                    "price": Decimal("1499.00"),
                    "seats": 250,
                },
                {
                    "event_code": "MUSIC-001",
                    "name": "Rhythm Nights Live",
                    "venue": "Mumbai Music Arena",
                    "category": "concert",
                    "days": 21,
                    "price": Decimal("2499.00"),
                    "seats": 180,
                },
                {
                    "event_code": "SPORT-001",
                    "name": "City Champions League",
                    "venue": "Ahmedabad Sports Arena",
                    "category": "sports",
                    "days": 28,
                    "price": Decimal("999.00"),
                    "seats": 500,
                },
                {
                    "event_code": "ART-001",
                    "name": "The Midnight Stage",
                    "venue": "Bengaluru Cultural Centre",
                    "category": "theatre",
                    "days": 30,
                    "price": Decimal("799.00"),
                    "seats": 0,
                },
                {
                    "event_code": "WORK-001",
                    "name": "AI Engineering Workshop",
                    "venue": "Hyderabad Innovation Hub",
                    "category": "workshop",
                    "days": 7,
                    "price": Decimal("499.00"),
                    "seats": 12,
                },
            ]

            for spec in specs:
                code = str(spec["event_code"])
                if event_repo.get_by_code(code) is not None:
                    skipped_count += 1
                    continue
                created_event = event_service.create_event(
                    admin_id=admin.id,
                    event_code=code,
                    name=str(spec["name"]),
                    description="Seeded demonstration event.",
                    venue=str(spec["venue"]),
                    category=str(spec["category"]),
                    event_datetime=now + timedelta(days=int(spec["days"])),  # type: ignore[arg-type]
                    ticket_price=spec["price"],  # type: ignore[arg-type]
                    seats_available=int(spec["seats"]),  # type: ignore[arg-type]
                    media_id=None,
                )
                created_count += 1
                if code == "TECH-001":
                    booking = booking_service.create_booking(
                        user_id=demo_user.id,
                        event_id=created_event.id,
                        tickets=2,
                    )
                    booking_service.cancel_booking(booking_id=booking.id, user_id=demo_user.id)
                    booking_service.create_booking(
                        user_id=demo_user.id,
                        event_id=created_event.id,
                        tickets=2,
                    )

            # Past demonstration event inserted directly with valid past timestamp
            if event_repo.get_by_code("PAST-001") is None:
                past_event = Event(
                    id=UUID(int=9999),
                    event_code="PAST-001",
                    name="Retrospective Cloud Forum",
                    description="Completed historical event.",
                    venue="Pune Tech Park",
                    category="technology",
                    event_datetime=datetime.now(UTC) - timedelta(days=10),
                    ticket_price=Decimal("599.00"),
                    total_capacity=100,
                    seats_available=100,
                    media_id=None,
                    created_by=admin.id,
                    created_at=now,
                    updated_at=now,
                    deleted_at=None,
                )
                with SqlAlchemyUnitOfWork(session):
                    event_repo.add(past_event)
                created_count += 1
            else:
                skipped_count += 1
    finally:
        engine.dispose()

    return created_count, skipped_count


def main() -> int:
    created, skipped = seed_demo_data()
    print(f"Seed complete: created={created}, skipped={skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
