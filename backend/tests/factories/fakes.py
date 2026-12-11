"""Deterministic in-memory fakes and test factories for isolated unit and API tests."""

from datetime import UTC, datetime, timedelta
from types import TracebackType
from uuid import UUID

from app.core.config import Settings
from app.core.constants import BookingStatus, SortDirection, UserRole
from app.modules.auth.models import RefreshSession
from app.modules.bookings.models import Booking, BookingIdempotencyKey
from app.modules.events.models import Event
from app.modules.events.protocols import EventSearchCriteria
from app.modules.media.models import MediaAsset
from app.modules.users.models import User


def build_test_settings(**overrides: object) -> Settings:
    """Create isolated test Settings without touching local .env."""
    base: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+psycopg://event_test:strong-test-pass@localhost:5432/event_booking_test",
        "jwt_secret_key": "test-jwt-secret-key-at-least-48-characters-long-001",
        "ticket_signing_secret": "test-ticket-secret-key-at-least-48-characters-001",
        "frontend_origin": "http://localhost:5173",
        "frontend_base_url": "http://localhost:5173",
        "cors_allowed_origins": ["http://localhost:5173"],
        "email_enabled": False,
        "email_backend": "fake",
    }
    base.update(overrides)
    return Settings(**base)


class FakeClock:
    """Controllable UTC clock for deterministic expiration and window tests."""

    def __init__(self, initial: datetime | None = None) -> None:
        self._now = initial or datetime(2026, 12, 11, 10, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> datetime:
        self._now = self._now + timedelta(**kwargs)
        return self._now


class FakeUnitOfWork:
    """In-memory Unit of Work tracking commit and rollback calls."""

    def __init__(self) -> None:
        self.committed = 0
        self.rolled_back = 0

    def __enter__(self) -> "FakeUnitOfWork":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1

    def flush(self) -> None:
        pass


class FakeUserRepository:
    """In-memory implementation of UserRepositoryProtocol."""

    def __init__(self) -> None:
        self.users_by_id: dict[UUID, User] = {}

    def add(self, user: User) -> None:
        self.users_by_id[user.id] = user

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.users_by_id.get(user_id)

    def get_by_email(self, normalized_email: str) -> User | None:
        for user in self.users_by_id.values():
            if user.email == normalized_email:
                return user
        return None


class FakeRefreshSessionRepository:
    """In-memory implementation of RefreshSessionRepositoryProtocol."""

    def __init__(self) -> None:
        self.sessions_by_id: dict[UUID, RefreshSession] = {}

    def add(self, session: RefreshSession) -> None:
        self.sessions_by_id[session.id] = session

    def get_by_token_hash(self, token_hash: str) -> RefreshSession | None:
        for session in self.sessions_by_id.values():
            if session.token_hash == token_hash:
                return session
        return None

    def get_by_token_hash_for_update(self, token_hash: str) -> RefreshSession | None:
        return self.get_by_token_hash(token_hash)

    def get_family_created_at(self, family_id: UUID) -> datetime | None:
        times = [s.created_at for s in self.sessions_by_id.values() if s.family_id == family_id]
        return min(times) if times else None

    def revoke_family(self, family_id: UUID, revoked_at: datetime) -> None:
        for session in self.sessions_by_id.values():
            if session.family_id == family_id and session.revoked_at is None:
                session.revoked_at = revoked_at


class FakeMediaRepository:
    """In-memory implementation of MediaRepositoryProtocol."""

    def __init__(self, event_repo: "FakeEventRepository | None" = None) -> None:
        self.assets_by_id: dict[UUID, MediaAsset] = {}
        self._event_repo = event_repo

    def add(self, asset: MediaAsset) -> None:
        self.assets_by_id[asset.id] = asset

    def get_by_id(self, media_id: UUID) -> MediaAsset | None:
        return self.assets_by_id.get(media_id)

    def is_referenced_by_active_event(self, media_id: UUID) -> bool:
        if self._event_repo is None:
            return False
        return any(
            ev.deleted_at is None and ev.media_id == media_id
            for ev in self._event_repo.events_by_id.values()
        )


class FakeEventRepository:
    """In-memory implementation of EventRepositoryProtocol."""

    def __init__(self) -> None:
        self.events_by_id: dict[UUID, Event] = {}
        self.confirmed_counts: dict[UUID, int] = {}

    def add(self, event: Event) -> None:
        self.events_by_id[event.id] = event

    def get_by_id(self, event_id: UUID, *, include_deleted: bool = False) -> Event | None:
        event = self.events_by_id.get(event_id)
        if event is None:
            return None
        if not include_deleted and event.deleted_at is not None:
            return None
        return event

    def get_by_ids(self, event_ids: list[UUID]) -> dict[UUID, Event]:
        return {eid: self.events_by_id[eid] for eid in event_ids if eid in self.events_by_id}

    def get_for_update(self, event_id: UUID) -> Event | None:
        return self.get_by_id(event_id, include_deleted=False)

    def get_by_code(self, event_code: str) -> Event | None:
        for event in self.events_by_id.values():
            if event.event_code == event_code:
                return event
        return None

    def has_confirmed_bookings(self, event_id: UUID) -> bool:
        return self.confirmed_counts.get(event_id, 0) > 0

    def list_upcoming(
        self,
        *,
        current_time: datetime,
        page: int,
        page_size: int,
    ) -> tuple[list[Event], int]:
        matching = [
            e
            for e in self.events_by_id.values()
            if e.deleted_at is None and e.event_datetime > current_time
        ]
        matching.sort(key=lambda e: (e.event_datetime, str(e.id)))
        total = len(matching)
        offset = (page - 1) * page_size
        return matching[offset : offset + page_size], total

    def list_admin_events(
        self,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Event], int]:
        matching = [e for e in self.events_by_id.values() if e.deleted_at is None]
        matching.sort(key=lambda e: (e.event_datetime, str(e.id)))
        total = len(matching)
        offset = (page - 1) * page_size
        return matching[offset : offset + page_size], total

    def search(
        self,
        *,
        criteria: EventSearchCriteria,
        current_time: datetime,
    ) -> tuple[list[Event], int]:
        results: list[Event] = []
        for event in self.events_by_id.values():
            if event.deleted_at is not None or event.event_datetime <= current_time:
                continue
            if criteria.name and criteria.name.lower() not in event.name.lower():
                continue
            if criteria.venue and criteria.venue.lower() not in event.venue.lower():
                continue
            if criteria.category and event.category != criteria.category:
                continue
            if criteria.date_from and event.event_datetime < criteria.date_from:
                continue
            if criteria.date_to and event.event_datetime >= criteria.date_to:
                continue
            if criteria.min_price is not None and event.ticket_price < criteria.min_price:
                continue
            if criteria.max_price is not None and event.ticket_price > criteria.max_price:
                continue
            results.append(event)

        reverse = criteria.sort_order == SortDirection.DESC
        results.sort(
            key=lambda e: (getattr(e, criteria.sort_by), str(e.id)),
            reverse=reverse,
        )
        total = len(results)
        offset = (criteria.page - 1) * criteria.page_size
        return results[offset : offset + criteria.page_size], total


class FakeBookingRepository:
    """In-memory implementation of BookingRepositoryProtocol."""

    def __init__(self) -> None:
        self.bookings_by_id: dict[UUID, Booking] = {}
        self.idempotency_keys: dict[tuple[UUID, str, str], BookingIdempotencyKey] = {}

    def add(self, booking: Booking) -> None:
        self.bookings_by_id[booking.id] = booking

    def get_by_id(self, booking_id: UUID) -> Booking | None:
        return self.bookings_by_id.get(booking_id)

    def get_by_id_and_owner(self, booking_id: UUID, user_id: UUID) -> Booking | None:
        booking = self.bookings_by_id.get(booking_id)
        if booking is None or booking.user_id != user_id:
            return None
        return booking

    def get_for_update(self, booking_id: UUID) -> Booking | None:
        return self.bookings_by_id.get(booking_id)

    def list_by_owner(
        self,
        *,
        user_id: UUID,
        page: int,
        page_size: int,
        status: str | None = None,
        sort_order: SortDirection = SortDirection.DESC,
    ) -> tuple[list[tuple[Booking, Event]], int]:
        raise NotImplementedError("Use FakeBookingRepository.attach_events in tests")

    def list_owner_bookings(
        self,
        *,
        user_id: UUID,
        page: int,
        page_size: int,
        status: str | None = None,
        sort_order: SortDirection = SortDirection.DESC,
    ) -> tuple[list[Booking], int]:
        matching = [
            b
            for b in self.bookings_by_id.values()
            if b.user_id == user_id and (status is None or b.status == status)
        ]
        matching.sort(
            key=lambda b: (b.booked_at, str(b.id)),
            reverse=(sort_order == SortDirection.DESC),
        )
        total = len(matching)
        offset = (page - 1) * page_size
        return matching[offset : offset + page_size], total

    def get_idempotency_record(
        self,
        *,
        user_id: UUID,
        operation: str,
        idempotency_key: str,
    ) -> BookingIdempotencyKey | None:
        return self.idempotency_keys.get((user_id, operation, idempotency_key))

    def add_idempotency_record(self, record: BookingIdempotencyKey) -> None:
        self.idempotency_keys[(record.user_id, record.operation, record.idempotency_key)] = record


__all__ = [
    "BookingStatus",
    "FakeBookingRepository",
    "FakeClock",
    "FakeEventRepository",
    "FakeMediaRepository",
    "FakeRefreshSessionRepository",
    "FakeUnitOfWork",
    "FakeUserRepository",
    "UserRole",
    "build_test_settings",
]
