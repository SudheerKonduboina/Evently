"""Application service owning atomic booking, cancellation, pricing, and idempotency."""

import hashlib
import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.constants import (
    DEFAULT_PAGE,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    MIN_PAGE_SIZE,
    BookingStatus,
    SortDirection,
)
from app.core.request_context import Clock
from app.database.unit_of_work import UnitOfWork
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
from app.modules.bookings.models import Booking, BookingIdempotencyKey
from app.modules.bookings.protocols import BookingRepositoryProtocol
from app.modules.events.models import Event
from app.modules.events.protocols import EventRepositoryProtocol

logger = logging.getLogger("app.bookings")

_BOOKING_REF_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_CREATE_BOOKING_OP = "create_booking"


def calculate_booking_total(unit_price: Decimal, tickets: int) -> Decimal:
    """Compute exact monetary total using Decimal arithmetic."""
    return (unit_price * tickets).quantize(Decimal("0.01"))


def generate_booking_reference() -> str:
    """Generate a human-friendly, non-sequentially predictable booking reference."""
    suffix = "".join(secrets.choice(_BOOKING_REF_ALPHABET) for _ in range(10))
    return f"BKG-{suffix}"


def _build_request_hash(*, event_id: UUID, tickets: int) -> str:
    canonical = f"{event_id}:{tickets}".encode()
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True)
class BookingView:
    """Booking joined with its associated event and server-derived eligibility flags."""

    booking: Booking
    event: Event
    can_cancel: bool
    can_download_ticket: bool
    event_has_started: bool


class BookingService:
    """Coordinates atomic ticket reservations, cancellations, and history."""

    def __init__(
        self,
        *,
        unit_of_work_factory: Callable[[], UnitOfWork],
        event_repository: EventRepositoryProtocol,
        booking_repository: BookingRepositoryProtocol,
        clock: Clock,
        settings: Settings,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._event_repo = event_repository
        self._booking_repo = booking_repository
        self._clock = clock
        self._settings = settings

    def create_booking(
        self,
        *,
        user_id: UUID,
        event_id: UUID,
        tickets: int,
        idempotency_key: str | None = None,
    ) -> Booking:
        booking, _ = self.create_booking_with_status(
            user_id=user_id,
            event_id=event_id,
            tickets=tickets,
            idempotency_key=idempotency_key,
        )
        return booking

    def create_booking_with_status(
        self,
        *,
        user_id: UUID,
        event_id: UUID,
        tickets: int,
        idempotency_key: str | None = None,
    ) -> tuple[Booking, bool]:
        """Persist a booking atomically and return (booking, created_new)."""
        if tickets < 1:
            raise ValidationDomainError("Ticket quantity must be a whole number of at least 1.")

        now = self._clock.now()
        cleaned_key = idempotency_key.strip() if idempotency_key else None
        request_hash = _build_request_hash(event_id=event_id, tickets=tickets)

        with self._uow_factory() as uow:
            if cleaned_key:
                existing_key = self._booking_repo.get_idempotency_record(
                    user_id=user_id,
                    operation=_CREATE_BOOKING_OP,
                    idempotency_key=cleaned_key,
                )
                if existing_key is not None and existing_key.expires_at > now:
                    if existing_key.request_hash != request_hash:
                        raise IdempotencyConflictError()
                    existing_booking = self._booking_repo.get_by_id_and_owner(
                        existing_key.booking_id, user_id
                    )
                    if existing_booking is not None:
                        return existing_booking, False

            event = self._event_repo.get_for_update(event_id)
            if event is None:
                raise EventNotFoundError()

            if now >= event.event_datetime:
                raise EventAlreadyStartedError()

            if event.seats_available < tickets:
                raise InsufficientSeatsError(
                    f"Only {event.seats_available} tickets are currently available."
                )

            unit_price = event.ticket_price.quantize(Decimal("0.01"))
            total_price = calculate_booking_total(unit_price=unit_price, tickets=tickets)

            booking = Booking(
                id=uuid4(),
                booking_reference=generate_booking_reference(),
                user_id=user_id,
                event_id=event.id,
                tickets=tickets,
                unit_price=unit_price,
                total_price=total_price,
                currency=self._settings.ticket_currency,
                status=BookingStatus.CONFIRMED.value,
                booked_at=now,
                cancelled_at=None,
                created_at=now,
                updated_at=now,
            )

            event.seats_available -= tickets
            event.updated_at = now
            self._booking_repo.add(booking)

            if cleaned_key:
                uow.flush()
                self._booking_repo.add_idempotency_record(
                    BookingIdempotencyKey(
                        id=uuid4(),
                        user_id=user_id,
                        operation=_CREATE_BOOKING_OP,
                        idempotency_key=cleaned_key,
                        request_hash=request_hash,
                        booking_id=booking.id,
                        created_at=now,
                        expires_at=now + timedelta(hours=24),
                    )
                )

        logger.info(
            "Booking created",
            extra={
                "event": "BOOKING_CREATED",
                "user_id": str(user_id),
                "event_id": str(event.id),
                "booking_id": str(booking.id),
                "ticket_quantity": tickets,
            },
        )
        return booking, True

    def cancel_booking(self, *, booking_id: UUID, user_id: UUID) -> Booking:
        now = self._clock.now()
        initial_booking = self._booking_repo.get_by_id_and_owner(booking_id, user_id)
        if initial_booking is None:
            raise BookingNotFoundError()

        with self._uow_factory():
            # Consistent lock order: Event -> Booking
            event = self._event_repo.get_for_update(initial_booking.event_id)
            if event is None:
                raise EventNotFoundError()

            booking = self._booking_repo.get_for_update(booking_id)
            if booking is None or booking.user_id != user_id:
                raise BookingNotFoundError()

            if booking.status == BookingStatus.CANCELLED.value:
                raise BookingAlreadyCancelledError()

            if now >= event.event_datetime:
                raise CancellationNotAllowedError("Bookings cannot be cancelled after event start.")

            booking.status = BookingStatus.CANCELLED.value
            booking.cancelled_at = now
            booking.updated_at = now
            event.seats_available += booking.tickets
            event.updated_at = now

        logger.info(
            "Booking cancelled",
            extra={
                "event": "BOOKING_CANCELLED",
                "user_id": str(user_id),
                "event_id": str(event.id),
                "booking_id": str(booking.id),
                "ticket_quantity": booking.tickets,
            },
        )
        return booking

    def get_my_booking(self, *, booking_id: UUID, user_id: UUID) -> BookingView:
        booking = self._booking_repo.get_by_id_and_owner(booking_id, user_id)
        if booking is None:
            raise BookingNotFoundError()
        event = self._event_repo.get_by_id(booking.event_id, include_deleted=True)
        if event is None:
            raise EventNotFoundError()
        return self._build_view(booking, event)

    def list_my_bookings(
        self,
        *,
        user_id: UUID,
        status: str | None = None,
        page: int = DEFAULT_PAGE,
        page_size: int = DEFAULT_PAGE_SIZE,
        sort_order: str = "desc",
    ) -> tuple[list[BookingView], int]:
        if page < 1 or page_size < MIN_PAGE_SIZE or page_size > MAX_PAGE_SIZE:
            raise ValidationDomainError("Invalid pagination parameters.")

        normalized_status: str | None = None
        if status is not None and status.strip():
            try:
                normalized_status = BookingStatus(status.strip().lower()).value
            except ValueError as exc:
                raise ValidationDomainError(
                    "Booking status must be confirmed or cancelled."
                ) from exc

        try:
            direction = SortDirection(sort_order.lower())
        except ValueError as exc:
            raise ValidationDomainError("Sort order must be asc or desc.") from exc

        bookings, total = self._booking_repo.list_owner_bookings(
            user_id=user_id,
            page=page,
            page_size=page_size,
            status=normalized_status,
            sort_order=direction,
        )
        events_by_id = self._event_repo.get_by_ids(list({b.event_id for b in bookings}))
        views = [self._build_view(b, events_by_id[b.event_id]) for b in bookings]
        return views, total

    def _build_view(self, booking: Booking, event: Event) -> BookingView:
        now = self._clock.now()
        event_has_started = now >= event.event_datetime
        is_confirmed = booking.status == BookingStatus.CONFIRMED.value
        return BookingView(
            booking=booking,
            event=event,
            can_cancel=is_confirmed and not event_has_started,
            can_download_ticket=is_confirmed,
            event_has_started=event_has_started,
        )
