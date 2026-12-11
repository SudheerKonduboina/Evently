"""Presentation-layer HTTP router for events, search, and seat inventory."""

from datetime import date, datetime
from decimal import Decimal
from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.authentication import get_current_user
from app.api.dependencies.authorization import require_admin
from app.api.dependencies.services import get_event_service
from app.core.constants import DEFAULT_PAGE, DEFAULT_PAGE_SIZE
from app.modules.events.models import Event
from app.modules.events.schemas import (
    AddSeatsRequest,
    AddSeatsResponse,
    EventCreateRequest,
    EventResponse,
    EventUpdateRequest,
)
from app.modules.events.service import EventService
from app.modules.users.models import User
from app.schemas.errors import ErrorResponse
from app.schemas.response import PaginationMeta, SuccessResponse

router = APIRouter(prefix="/events", tags=["Events"])
admin_router = APIRouter(prefix="/admin/events", tags=["Admin Events"])


def _to_event_response(event: Event, service: EventService) -> EventResponse:
    status, is_bookable = service.compute_lifecycle_status(event)
    image_url = f"/api/media/events/{event.media_id}/cover" if event.media_id else None
    thumbnail_url = f"/api/media/events/{event.media_id}/thumbnail" if event.media_id else None
    return EventResponse(
        id=event.id,
        event_code=event.event_code,
        name=event.name,
        description=event.description,
        venue=event.venue,
        category=event.category,
        event_datetime=event.event_datetime,
        ticket_price=event.ticket_price,
        total_capacity=event.total_capacity,
        seats_available=event.seats_available,
        status=status,
        is_bookable=is_bookable,
        media_id=event.media_id,
        image_url=image_url,
        thumbnail_url=thumbnail_url,
        created_at=event.created_at,
        updated_at=event.updated_at,
    )


def _pagination_meta(page: int, page_size: int, total_items: int) -> PaginationMeta:
    total_pages = ceil(total_items / page_size) if total_items > 0 else 0
    return PaginationMeta(
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages,
    )


@router.post(
    "",
    status_code=201,
    response_model=SuccessResponse[EventResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def create_event(
    payload: EventCreateRequest,
    admin_user: Annotated[User, Depends(require_admin)],
    event_service: Annotated[EventService, Depends(get_event_service)],
) -> SuccessResponse[EventResponse]:
    """Create a new upcoming event (Administrator only)."""
    event = event_service.create_event(
        admin_id=admin_user.id,
        event_code=payload.event_code,
        name=payload.name,
        description=payload.description,
        venue=payload.venue,
        category=payload.category.value,
        event_datetime=payload.event_datetime,
        ticket_price=payload.ticket_price,
        seats_available=payload.seats_available,
        media_id=payload.media_id,
    )
    return SuccessResponse(
        message="Event created successfully.",
        data=_to_event_response(event, event_service),
    )


@router.get(
    "",
    status_code=200,
    response_model=SuccessResponse[list[EventResponse]],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_upcoming_events(
    _: Annotated[User, Depends(get_current_user)],
    event_service: Annotated[EventService, Depends(get_event_service)],
    page: Annotated[int, Query(ge=1)] = DEFAULT_PAGE,
    page_size: Annotated[int, Query(ge=1, le=100)] = DEFAULT_PAGE_SIZE,
) -> SuccessResponse[list[EventResponse]]:
    """Retrieve paginated upcoming events including sold-out events."""
    items, total = event_service.list_upcoming(page=page, page_size=page_size)
    return SuccessResponse(
        data=[_to_event_response(item, event_service) for item in items],
        meta=_pagination_meta(page, page_size, total),
    )


@router.get(
    "/search",
    status_code=200,
    response_model=SuccessResponse[list[EventResponse]],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def search_events(
    _: Annotated[User, Depends(get_current_user)],
    event_service: Annotated[EventService, Depends(get_event_service)],
    name: Annotated[str | None, Query()] = None,
    venue: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    date_from: Annotated[date | datetime | None, Query()] = None,
    date_to: Annotated[date | datetime | None, Query()] = None,
    min_price: Annotated[Decimal | None, Query()] = None,
    max_price: Annotated[Decimal | None, Query()] = None,
    sort_by: Annotated[str, Query()] = "event_datetime",
    sort_order: Annotated[str, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = DEFAULT_PAGE,
    page_size: Annotated[int, Query(ge=1, le=100)] = DEFAULT_PAGE_SIZE,
) -> SuccessResponse[list[EventResponse]]:
    """Search and filter upcoming events using combined database-level criteria."""
    items, total = event_service.search_events(
        name=name,
        venue=venue,
        category=category,
        date_from=date_from,
        date_to=date_to,
        min_price=min_price,
        max_price=max_price,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    return SuccessResponse(
        data=[_to_event_response(item, event_service) for item in items],
        meta=_pagination_meta(page, page_size, total),
    )


@router.get(
    "/{event_id}",
    status_code=200,
    response_model=SuccessResponse[EventResponse],
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_event_detail(
    event_id: UUID,
    _: Annotated[User, Depends(get_current_user)],
    event_service: Annotated[EventService, Depends(get_event_service)],
) -> SuccessResponse[EventResponse]:
    """Retrieve complete details for a single active event."""
    event = event_service.get_event(event_id)
    return SuccessResponse(data=_to_event_response(event, event_service))


@router.put(
    "/{event_id}",
    status_code=200,
    response_model=SuccessResponse[EventResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_event(
    event_id: UUID,
    payload: EventUpdateRequest,
    _: Annotated[User, Depends(require_admin)],
    event_service: Annotated[EventService, Depends(get_event_service)],
) -> SuccessResponse[EventResponse]:
    """Replace event metadata without overwriting seat inventory (Administrator only)."""
    event = event_service.update_event(
        event_id=event_id,
        event_code=payload.event_code,
        name=payload.name,
        description=payload.description,
        venue=payload.venue,
        category=payload.category.value,
        event_datetime=payload.event_datetime,
        ticket_price=payload.ticket_price,
        media_id=payload.media_id,
    )
    return SuccessResponse(
        message="Event updated successfully.",
        data=_to_event_response(event, event_service),
    )


@router.delete(
    "/{event_id}",
    status_code=204,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def delete_event(
    event_id: UUID,
    _: Annotated[User, Depends(require_admin)],
    event_service: Annotated[EventService, Depends(get_event_service)],
) -> None:
    """Soft-delete an event that has no confirmed bookings (Administrator only)."""
    event_service.delete_event(event_id)


@router.delete(
    "/{event_id}/image",
    status_code=200,
    response_model=SuccessResponse[EventResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
def remove_event_image(
    event_id: UUID,
    _: Annotated[User, Depends(require_admin)],
    event_service: Annotated[EventService, Depends(get_event_service)],
) -> SuccessResponse[EventResponse]:
    """Detach the cover image from an event (Administrator only)."""
    event = event_service.remove_event_image(event_id)
    return SuccessResponse(
        message="Event image removed.",
        data=_to_event_response(event, event_service),
    )


@router.post(
    "/{event_id}/add-seats",
    status_code=200,
    response_model=SuccessResponse[AddSeatsResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def add_event_seats(
    event_id: UUID,
    payload: AddSeatsRequest,
    _: Annotated[User, Depends(require_admin)],
    event_service: Annotated[EventService, Depends(get_event_service)],
) -> SuccessResponse[AddSeatsResponse]:
    """Atomically increase total capacity and available seats (Administrator only)."""
    event = event_service.add_seats(event_id=event_id, seats=payload.seats)
    return SuccessResponse(
        message=f"{payload.seats} seats added successfully.",
        data=AddSeatsResponse(
            event_id=event.id,
            seats_added=payload.seats,
            total_capacity=event.total_capacity,
            seats_available=event.seats_available,
        ),
    )


@admin_router.get(
    "",
    status_code=200,
    response_model=SuccessResponse[list[EventResponse]],
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def list_all_admin_events(
    _: Annotated[User, Depends(require_admin)],
    event_service: Annotated[EventService, Depends(get_event_service)],
    page: Annotated[int, Query(ge=1)] = DEFAULT_PAGE,
    page_size: Annotated[int, Query(ge=1, le=100)] = DEFAULT_PAGE_SIZE,
) -> SuccessResponse[list[EventResponse]]:
    """Retrieve all active (upcoming, sold-out, and past) events for administrators."""
    items, total = event_service.list_admin_events(page=page, page_size=page_size)
    return SuccessResponse(
        data=[_to_event_response(item, event_service) for item in items],
        meta=_pagination_meta(page, page_size, total),
    )
