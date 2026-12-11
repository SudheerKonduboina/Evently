"""Event repository protocol and immutable search criteria."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.core.constants import DEFAULT_PAGE, DEFAULT_PAGE_SIZE, SortDirection
from app.modules.events.models import Event


@dataclass(frozen=True)
class EventSearchCriteria:
    """Validated query parameters for database-level event search."""

    name: str | None = None
    venue: str | None = None
    category: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    sort_by: str = "event_datetime"
    sort_order: SortDirection = SortDirection.ASC
    page: int = DEFAULT_PAGE
    page_size: int = DEFAULT_PAGE_SIZE


class EventRepositoryProtocol(Protocol):
    """Persistence contract for events and seat inventory."""

    def add(self, event: Event) -> None: ...

    def get_by_id(self, event_id: UUID, *, include_deleted: bool = False) -> Event | None: ...

    def get_by_ids(self, event_ids: list[UUID]) -> dict[UUID, Event]: ...

    def get_for_update(self, event_id: UUID) -> Event | None: ...

    def get_by_code(self, event_code: str) -> Event | None: ...

    def has_confirmed_bookings(self, event_id: UUID) -> bool: ...

    def list_upcoming(
        self,
        *,
        current_time: datetime,
        page: int,
        page_size: int,
    ) -> tuple[list[Event], int]: ...

    def list_admin_events(
        self,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Event], int]: ...

    def search(
        self,
        *,
        criteria: EventSearchCriteria,
        current_time: datetime,
    ) -> tuple[list[Event], int]: ...
