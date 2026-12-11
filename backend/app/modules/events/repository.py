"""SQLAlchemy repository for events with parameterized search and row locking."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, asc, desc, func, select
from sqlalchemy.orm import Session

from app.core.constants import BookingStatus, SortDirection
from app.modules.bookings.models import Booking
from app.modules.events.models import Event
from app.modules.events.protocols import EventSearchCriteria

_ALLOWED_SORT_COLUMNS: dict[str, object] = {
    "event_datetime": Event.event_datetime,
    "ticket_price": Event.ticket_price,
    "name": Event.name,
    "created_at": Event.created_at,
    "seats_available": Event.seats_available,
}


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SqlAlchemyEventRepository:
    """PostgreSQL persistence for Event entities."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, event: Event) -> None:
        self._session.add(event)

    def get_by_id(self, event_id: UUID, *, include_deleted: bool = False) -> Event | None:
        statement = select(Event).where(Event.id == event_id)
        if not include_deleted:
            statement = statement.where(Event.deleted_at.is_(None))
        return self._session.execute(statement).scalar_one_or_none()

    def get_by_ids(self, event_ids: list[UUID]) -> dict[UUID, Event]:
        if not event_ids:
            return {}
        statement = select(Event).where(Event.id.in_(event_ids))
        events = self._session.execute(statement).scalars().all()
        return {event.id: event for event in events}

    def get_for_update(self, event_id: UUID) -> Event | None:
        statement = (
            select(Event)
            .where(Event.id == event_id, Event.deleted_at.is_(None))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.execute(statement).scalar_one_or_none()

    def get_by_code(self, event_code: str) -> Event | None:
        statement = select(Event).where(Event.event_code == event_code)
        return self._session.execute(statement).scalar_one_or_none()

    def has_confirmed_bookings(self, event_id: UUID) -> bool:
        statement = select(func.count(Booking.id)).where(
            Booking.event_id == event_id,
            Booking.status == BookingStatus.CONFIRMED.value,
        )
        return int(self._session.execute(statement).scalar_one()) > 0

    def list_upcoming(
        self,
        *,
        current_time: datetime,
        page: int,
        page_size: int,
    ) -> tuple[list[Event], int]:
        filters = [
            Event.deleted_at.is_(None),
            Event.event_datetime > current_time,
        ]
        total_stmt = select(func.count(Event.id)).where(*filters)
        total = int(self._session.execute(total_stmt).scalar_one())

        offset = (page - 1) * page_size
        items_stmt = (
            select(Event)
            .where(*filters)
            .order_by(asc(Event.event_datetime), asc(Event.id))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total

    def list_admin_events(
        self,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Event], int]:
        filters = [Event.deleted_at.is_(None)]
        total_stmt = select(func.count(Event.id)).where(*filters)
        total = int(self._session.execute(total_stmt).scalar_one())

        offset = (page - 1) * page_size
        items_stmt = (
            select(Event)
            .where(*filters)
            .order_by(asc(Event.event_datetime), asc(Event.id))
            .offset(offset)
            .limit(page_size)
        )
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total

    def search(
        self,
        *,
        criteria: EventSearchCriteria,
        current_time: datetime,
    ) -> tuple[list[Event], int]:
        filters: list[ColumnElement[bool]] = [
            Event.deleted_at.is_(None),
            Event.event_datetime > current_time,
        ]

        if criteria.name:
            pattern = f"%{_escape_like(criteria.name)}%"
            filters.append(Event.name.ilike(pattern, escape="\\"))
        if criteria.venue:
            pattern = f"%{_escape_like(criteria.venue)}%"
            filters.append(Event.venue.ilike(pattern, escape="\\"))
        if criteria.category:
            filters.append(Event.category == criteria.category)
        if criteria.date_from is not None:
            filters.append(Event.event_datetime >= criteria.date_from)
        if criteria.date_to is not None:
            filters.append(Event.event_datetime < criteria.date_to)
        if criteria.min_price is not None:
            filters.append(Event.ticket_price >= criteria.min_price)
        if criteria.max_price is not None:
            filters.append(Event.ticket_price <= criteria.max_price)

        total_stmt = select(func.count(Event.id)).where(*filters)
        total = int(self._session.execute(total_stmt).scalar_one())

        sort_column = _ALLOWED_SORT_COLUMNS[criteria.sort_by]
        order_fn = desc if criteria.sort_order == SortDirection.DESC else asc
        offset = (criteria.page - 1) * criteria.page_size

        items_stmt = (
            select(Event)
            .where(*filters)
            .order_by(order_fn(sort_column), order_fn(Event.id))  # type: ignore[arg-type]
            .offset(offset)
            .limit(criteria.page_size)
        )
        items = list(self._session.execute(items_stmt).scalars().all())
        return items, total
