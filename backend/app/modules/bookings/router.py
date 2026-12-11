"""Presentation-layer HTTP router for ticket booking, history, and cancellation."""

from math import ceil
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request

from app.api.dependencies.authentication import get_current_user
from app.api.dependencies.services import get_booking_service, get_event_service
from app.core.constants import DEFAULT_PAGE, DEFAULT_PAGE_SIZE
from app.exceptions.domain import CancellationNotAllowedError
from app.modules.bookings.schemas import (
    BookingResponse,
    CancelBookingResponse,
    CreateBookingRequest,
)
from app.modules.bookings.service import BookingService, BookingView
from app.modules.events.service import EventService
from app.modules.users.models import User
from app.schemas.errors import ErrorResponse
from app.schemas.response import PaginationMeta, SuccessResponse

bookings_router = APIRouter(prefix="/bookings", tags=["Bookings"])
event_booking_router = APIRouter(prefix="/events", tags=["Bookings"])


def _view_to_response(view: BookingView) -> BookingResponse:
    booking = view.booking
    event = view.event
    thumb_url = f"/api/media/events/{event.media_id}/thumbnail" if event.media_id else None
    download_url = f"/api/bookings/{booking.id}/ticket" if view.can_download_ticket else None
    return BookingResponse(
        id=booking.id,
        booking_reference=booking.booking_reference,
        event_id=booking.event_id,
        event_code=event.event_code,
        event_name=event.name,
        event_venue=event.venue,
        event_datetime=event.event_datetime,
        event_thumbnail_url=thumb_url,
        tickets=booking.tickets,
        unit_price=booking.unit_price,
        total_price=booking.total_price,
        currency=booking.currency,
        status=booking.status,
        booked_at=booking.booked_at,
        cancelled_at=booking.cancelled_at,
        can_cancel=view.can_cancel,
        can_download_ticket=view.can_download_ticket,
        event_has_started=view.event_has_started,
        ticket_download_url=download_url,
    )


@event_booking_router.post(
    "/{event_id}/book",
    status_code=201,
    response_model=SuccessResponse[BookingResponse],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def book_event(
    event_id: UUID,
    payload: CreateBookingRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    booking_service: Annotated[BookingService, Depends(get_booking_service)],
    event_service: Annotated[EventService, Depends(get_event_service)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> SuccessResponse[BookingResponse]:
    """Reserve seats atomically and persist a confirmed ticket booking."""
    booking, is_new_booking = booking_service.create_booking_with_status(
        user_id=current_user.id,
        event_id=event_id,
        tickets=payload.tickets,
        idempotency_key=idempotency_key,
    )
    event = event_service.get_event(event_id)

    notifier = getattr(request.app.state, "notification_service", None)
    if is_new_booking and notifier is not None:
        background_tasks.add_task(
            notifier.send_booking_confirmation,
            customer_name=current_user.name,
            recipient_email=current_user.email,
            booking_reference=booking.booking_reference,
            event_name=event.name,
            event_code=event.event_code,
            event_venue=event.venue,
            event_datetime=event.event_datetime,
            tickets=booking.tickets,
            unit_price=booking.unit_price,
            total_price=booking.total_price,
            currency=booking.currency,
        )

    view = booking_service.get_my_booking(booking_id=booking.id, user_id=current_user.id)
    return SuccessResponse(
        message="Booking confirmed successfully.",
        data=_view_to_response(view),
    )


@bookings_router.get(
    "/me",
    status_code=200,
    response_model=SuccessResponse[list[BookingResponse]],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def list_my_bookings(
    current_user: Annotated[User, Depends(get_current_user)],
    booking_service: Annotated[BookingService, Depends(get_booking_service)],
    status: Annotated[str | None, Query()] = None,
    sort_order: Annotated[str, Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = DEFAULT_PAGE,
    page_size: Annotated[int, Query(ge=1, le=100)] = DEFAULT_PAGE_SIZE,
) -> SuccessResponse[list[BookingResponse]]:
    """Retrieve paginated confirmed and cancelled bookings for the authenticated user."""
    views, total = booking_service.list_my_bookings(
        user_id=current_user.id,
        status=status,
        page=page,
        page_size=page_size,
        sort_order=sort_order,
    )
    total_pages = ceil(total / page_size) if total > 0 else 0
    return SuccessResponse(
        data=[_view_to_response(v) for v in views],
        meta=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=total_pages,
        ),
    )


@bookings_router.get(
    "/{booking_id}",
    status_code=200,
    response_model=SuccessResponse[BookingResponse],
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_booking_detail(
    booking_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    booking_service: Annotated[BookingService, Depends(get_booking_service)],
) -> SuccessResponse[BookingResponse]:
    """Retrieve a single booking belonging to the authenticated owner."""
    view = booking_service.get_my_booking(booking_id=booking_id, user_id=current_user.id)
    return SuccessResponse(data=_view_to_response(view))


@bookings_router.post(
    "/{booking_id}/cancel",
    status_code=200,
    response_model=SuccessResponse[CancelBookingResponse],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def cancel_booking(
    booking_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    booking_service: Annotated[BookingService, Depends(get_booking_service)],
) -> SuccessResponse[CancelBookingResponse]:
    """Atomically cancel an owned confirmed booking and restore seats prior to event start."""
    cancelled = booking_service.cancel_booking(
        booking_id=booking_id,
        user_id=current_user.id,
    )
    if cancelled.cancelled_at is None:
        raise CancellationNotAllowedError("Booking cancellation could not be confirmed.")
    return SuccessResponse(
        message="Booking cancelled successfully.",
        data=CancelBookingResponse(
            id=cancelled.id,
            booking_reference=cancelled.booking_reference,
            status=cancelled.status,
            tickets_restored=cancelled.tickets,
            cancelled_at=cancelled.cancelled_at,
            can_cancel=False,
            can_download_ticket=False,
        ),
    )
