"""Application service owning event lifecycle, search criteria, and seat additions."""

import logging
import re
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from app.core.config import Settings
from app.core.constants import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    MAX_EVENT_CODE_LENGTH,
    MAX_PAGE_SIZE,
    MIN_PAGE_SIZE,
    EventCategory,
    SortDirection,
)
from app.core.request_context import Clock
from app.database.unit_of_work import UnitOfWork
from app.exceptions.domain import (
    DuplicateEventCodeError,
    EventHasActiveBookingsError,
    EventNotFoundError,
    MediaNotFoundError,
    ValidationDomainError,
)
from app.modules.events.models import Event
from app.modules.events.protocols import EventRepositoryProtocol, EventSearchCriteria
from app.modules.media.protocols import MediaRepositoryProtocol

logger = logging.getLogger("app.events")

_EVENT_CODE_PATTERN = re.compile(r"^[A-Z0-9_-]+$")
_VALID_SORT_FIELDS = frozenset(
    {"event_datetime", "ticket_price", "name", "created_at", "seats_available"}
)


def normalize_event_code(raw_code: str) -> str:
    """Trim, uppercase, and validate event codes against approved character policy."""
    normalized = raw_code.strip().upper()
    if not normalized or len(normalized) > MAX_EVENT_CODE_LENGTH:
        raise ValidationDomainError(
            f"Event code must be between 1 and {MAX_EVENT_CODE_LENGTH} characters."
        )
    if not _EVENT_CODE_PATTERN.match(normalized):
        raise ValidationDomainError(
            "Event code may only contain letters, numbers, hyphens, and underscores."
        )
    return normalized


def _normalize_category(category: str) -> str:
    normalized = category.strip().lower()
    valid = {item.value for item in EventCategory}
    if normalized not in valid:
        raise ValidationDomainError("Unsupported event category.")
    return normalized


def _quantize_price(price: Decimal) -> Decimal:
    if price < Decimal("0.00"):
        raise ValidationDomainError("Ticket price cannot be negative.")
    return price.quantize(Decimal("0.01"))


class EventService:
    """Coordinates event CRUD, parameterized search, and atomic seat additions."""

    def __init__(
        self,
        *,
        unit_of_work_factory: Callable[[], UnitOfWork],
        event_repository: EventRepositoryProtocol,
        media_repository: MediaRepositoryProtocol,
        clock: Clock,
        settings: Settings,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._event_repo = event_repository
        self._media_repo = media_repository
        self._clock = clock
        self._settings = settings

    def compute_lifecycle_status(self, event: Event) -> tuple[str, bool]:
        """Derive authoritative event lifecycle state and bookability."""
        if event.deleted_at is not None:
            return "deleted", False
        if self._clock.now() >= event.event_datetime:
            return "started", False
        if event.seats_available <= 0:
            return "sold_out", False
        return "upcoming", True

    def create_event(
        self,
        *,
        admin_id: UUID,
        event_code: str,
        name: str,
        description: str | None,
        venue: str,
        category: str,
        event_datetime: datetime,
        ticket_price: Decimal,
        seats_available: int,
        media_id: UUID | None,
    ) -> Event:
        normalized_code = normalize_event_code(event_code)
        normalized_category = _normalize_category(category)
        normalized_price = _quantize_price(ticket_price)
        event_dt_utc = event_datetime.astimezone(UTC)
        now = self._clock.now()

        if event_dt_utc <= now:
            raise ValidationDomainError("Event date and time must be in the future.")
        if seats_available < 0:
            raise ValidationDomainError("Available seats cannot be negative.")

        with self._uow_factory():
            if self._event_repo.get_by_code(normalized_code) is not None:
                raise DuplicateEventCodeError()
            if media_id is not None and self._media_repo.get_by_id(media_id) is None:
                raise MediaNotFoundError()

            event = Event(
                id=uuid4(),
                event_code=normalized_code,
                name=name.strip(),
                description=description.strip() if description else None,
                venue=venue.strip(),
                category=normalized_category,
                event_datetime=event_dt_utc,
                ticket_price=normalized_price,
                total_capacity=seats_available,
                seats_available=seats_available,
                media_id=media_id,
                created_by=admin_id,
                created_at=now,
                updated_at=now,
                deleted_at=None,
            )
            self._event_repo.add(event)

        logger.info(
            "Event created",
            extra={
                "event": "EVENT_CREATED",
                "user_id": str(admin_id),
                "event_id": str(event.id),
            },
        )
        return event

    def get_event(self, event_id: UUID) -> Event:
        event = self._event_repo.get_by_id(event_id, include_deleted=False)
        if event is None:
            raise EventNotFoundError()
        return event

    def list_upcoming(
        self,
        *,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[Event], int]:
        self._validate_pagination(page, page_size)
        return self._event_repo.list_upcoming(
            current_time=self._clock.now(),
            page=page,
            page_size=page_size,
        )

    def list_admin_events(
        self,
        *,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[Event], int]:
        self._validate_pagination(page, page_size)
        return self._event_repo.list_admin_events(page=page, page_size=page_size)

    def search_events(
        self,
        *,
        name: str | None = None,
        venue: str | None = None,
        category: str | None = None,
        date_from: date | datetime | None = None,
        date_to: date | datetime | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        sort_by: str = "event_datetime",
        sort_order: str = "asc",
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[Event], int]:
        self._validate_pagination(page, page_size)
        if sort_by not in _VALID_SORT_FIELDS:
            raise ValidationDomainError("Unsupported sort field.")
        try:
            direction = SortDirection(sort_order.lower())
        except ValueError as exc:
            raise ValidationDomainError("Sort order must be asc or desc.") from exc

        normalized_category = (
            _normalize_category(category) if category and category.strip() else None
        )

        if min_price is not None and min_price < Decimal("0.00"):
            raise ValidationDomainError("Minimum price cannot be negative.")
        if max_price is not None and max_price < Decimal("0.00"):
            raise ValidationDomainError("Maximum price cannot be negative.")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise ValidationDomainError("Minimum price cannot exceed maximum price.")

        app_tz = ZoneInfo(self._settings.app_timezone)
        bound_from = self._resolve_date_start(date_from, app_tz) if date_from is not None else None
        bound_to = (
            self._resolve_date_end_exclusive(date_to, app_tz) if date_to is not None else None
        )
        if bound_from is not None and bound_to is not None and bound_from >= bound_to:
            raise ValidationDomainError("Starting date must not be later than ending date.")

        criteria = EventSearchCriteria(
            name=name.strip() if name and name.strip() else None,
            venue=venue.strip() if venue and venue.strip() else None,
            category=normalized_category,
            date_from=bound_from,
            date_to=bound_to,
            min_price=min_price,
            max_price=max_price,
            sort_by=sort_by,
            sort_order=direction,
            page=page,
            page_size=page_size,
        )
        return self._event_repo.search(criteria=criteria, current_time=self._clock.now())

    def update_event(
        self,
        *,
        event_id: UUID,
        event_code: str,
        name: str,
        description: str | None,
        venue: str,
        category: str,
        event_datetime: datetime,
        ticket_price: Decimal,
        media_id: UUID | None,
    ) -> Event:
        normalized_code = normalize_event_code(event_code)
        normalized_category = _normalize_category(category)
        normalized_price = _quantize_price(ticket_price)
        event_dt_utc = event_datetime.astimezone(UTC)
        now = self._clock.now()

        with self._uow_factory():
            event = self._event_repo.get_for_update(event_id)
            if event is None:
                raise EventNotFoundError()

            existing_with_code = self._event_repo.get_by_code(normalized_code)
            if existing_with_code is not None and existing_with_code.id != event.id:
                raise DuplicateEventCodeError()

            if event_dt_utc <= now and self._event_repo.has_confirmed_bookings(event.id):
                raise ValidationDomainError(
                    "Cannot reschedule an event with confirmed bookings into the past."
                )

            if media_id is not None and self._media_repo.get_by_id(media_id) is None:
                raise MediaNotFoundError()

            event.event_code = normalized_code
            event.name = name.strip()
            event.description = description.strip() if description else None
            event.venue = venue.strip()
            event.category = normalized_category
            event.event_datetime = event_dt_utc
            event.ticket_price = normalized_price
            event.media_id = media_id
            event.updated_at = now

        logger.info(
            "Event updated",
            extra={"event": "EVENT_UPDATED", "event_id": str(event.id)},
        )
        return event

    def delete_event(self, event_id: UUID) -> None:
        now = self._clock.now()
        with self._uow_factory():
            event = self._event_repo.get_for_update(event_id)
            if event is None:
                raise EventNotFoundError()
            if self._event_repo.has_confirmed_bookings(event.id):
                raise EventHasActiveBookingsError()
            event.deleted_at = now
            event.updated_at = now

        logger.info(
            "Event soft-deleted",
            extra={"event": "EVENT_DELETED", "event_id": str(event_id)},
        )

    def remove_event_image(self, event_id: UUID) -> Event:
        now = self._clock.now()
        with self._uow_factory():
            event = self._event_repo.get_for_update(event_id)
            if event is None:
                raise EventNotFoundError()
            event.media_id = None
            event.updated_at = now

        logger.info(
            "Event image removed",
            extra={"event": "EVENT_IMAGE_REMOVED", "event_id": str(event_id)},
        )
        return event

    def add_seats(self, *, event_id: UUID, seats: int) -> Event:
        if seats < 1:
            raise ValidationDomainError("Seats to add must be a positive whole number.")
        now = self._clock.now()

        with self._uow_factory():
            event = self._event_repo.get_for_update(event_id)
            if event is None:
                raise EventNotFoundError()
            event.total_capacity += seats
            event.seats_available += seats
            event.updated_at = now

        logger.info(
            "Seats added to event",
            extra={"event": "EVENT_SEATS_ADDED", "event_id": str(event.id)},
        )
        return event

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1:
            raise ValidationDomainError("Page must be at least 1.")
        if page_size < MIN_PAGE_SIZE or page_size > MAX_PAGE_SIZE:
            raise ValidationDomainError(
                f"Page size must be between {MIN_PAGE_SIZE} and {MAX_PAGE_SIZE}."
            )

    @staticmethod
    def _resolve_date_start(value: date | datetime, app_tz: ZoneInfo) -> datetime:
        if isinstance(value, datetime):
            return (
                value.replace(tzinfo=app_tz).astimezone(UTC)
                if value.tzinfo is None
                else value.astimezone(UTC)
            )
        return datetime.combine(value, time.min, tzinfo=app_tz).astimezone(UTC)

    @staticmethod
    def _resolve_date_end_exclusive(value: date | datetime, app_tz: ZoneInfo) -> datetime:
        if isinstance(value, datetime):
            dt = (
                value.replace(tzinfo=app_tz).astimezone(UTC)
                if value.tzinfo is None
                else value.astimezone(UTC)
            )
            return dt + timedelta(microseconds=1)
        next_day = value + timedelta(days=1)
        return datetime.combine(next_day, time.min, tzinfo=app_tz).astimezone(UTC)
