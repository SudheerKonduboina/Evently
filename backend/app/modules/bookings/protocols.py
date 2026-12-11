"""Booking repository interface."""

from typing import Protocol
from uuid import UUID

from app.core.constants import SortDirection
from app.modules.bookings.models import Booking, BookingIdempotencyKey


class BookingRepositoryProtocol(Protocol):
    """Persistence contract for bookings and scoped idempotency records."""

    def add(self, booking: Booking) -> None: ...

    def get_by_id(self, booking_id: UUID) -> Booking | None: ...

    def get_by_id_and_owner(self, booking_id: UUID, user_id: UUID) -> Booking | None: ...

    def get_for_update(self, booking_id: UUID) -> Booking | None: ...

    def list_owner_bookings(
        self,
        *,
        user_id: UUID,
        page: int,
        page_size: int,
        status: str | None = None,
        sort_order: SortDirection = SortDirection.DESC,
    ) -> tuple[list[Booking], int]: ...

    def get_idempotency_record(
        self,
        *,
        user_id: UUID,
        operation: str,
        idempotency_key: str,
    ) -> BookingIdempotencyKey | None: ...

    def add_idempotency_record(self, record: BookingIdempotencyKey) -> None: ...
