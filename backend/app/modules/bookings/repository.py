"""SQLAlchemy repository for bookings and idempotency keys."""

from uuid import UUID

from sqlalchemy import ColumnElement, asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.constants import SortDirection
from app.modules.bookings.models import Booking, BookingIdempotencyKey


class SqlAlchemyBookingRepository:
    """PostgreSQL persistence for Booking and BookingIdempotencyKey entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, booking: Booking) -> None:
        self._session.add(booking)

    def get_by_id(self, booking_id: UUID) -> Booking | None:
        statement = select(Booking).where(Booking.id == booking_id)
        return self._session.execute(statement).scalar_one_or_none()

    def get_by_id_and_owner(self, booking_id: UUID, user_id: UUID) -> Booking | None:
        statement = select(Booking).where(
            Booking.id == booking_id,
            Booking.user_id == user_id,
        )
        return self._session.execute(statement).scalar_one_or_none()

    def get_for_update(self, booking_id: UUID) -> Booking | None:
        statement = (
            select(Booking)
            .where(Booking.id == booking_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(statement).scalar_one_or_none()

    def list_owner_bookings(
        self,
        *,
        user_id: UUID,
        page: int,
        page_size: int,
        status: str | None = None,
        sort_order: SortDirection = SortDirection.DESC,
    ) -> tuple[list[Booking], int]:
        filters: list[ColumnElement[bool]] = [Booking.user_id == user_id]
        if status is not None:
            filters.append(Booking.status == status)

        total_stmt = select(func.count(Booking.id)).where(*filters)
        total = int(self._session.execute(total_stmt).scalar_one())

        order_fn = desc if sort_order == SortDirection.DESC else asc
        offset = (page - 1) * page_size
        items_stmt = (
            select(Booking)
            .where(*filters)
            .order_by(order_fn(Booking.booked_at), order_fn(Booking.id))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total

    def get_idempotency_record(
        self,
        *,
        user_id: UUID,
        operation: str,
        idempotency_key: str,
    ) -> BookingIdempotencyKey | None:
        statement = select(BookingIdempotencyKey).where(
            BookingIdempotencyKey.user_id == user_id,
            BookingIdempotencyKey.operation == operation,
            BookingIdempotencyKey.idempotency_key == idempotency_key,
        )
        return self._session.execute(statement).scalar_one_or_none()

    def add_idempotency_record(self, record: BookingIdempotencyKey) -> None:
        self._session.add(record)
