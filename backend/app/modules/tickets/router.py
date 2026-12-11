"""Presentation-layer HTTP routes for PDF ticket downloads and QR verification."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.api.dependencies.authentication import get_current_user
from app.api.dependencies.authorization import require_admin
from app.api.dependencies.services import get_ticket_service
from app.modules.tickets.schemas import TicketVerificationResponse, VerifyTicketRequest
from app.modules.tickets.service import TicketService
from app.modules.users.models import User
from app.schemas.errors import ErrorResponse
from app.schemas.response import SuccessResponse

bookings_ticket_router = APIRouter(prefix="/bookings", tags=["Tickets"])
tickets_verify_router = APIRouter(prefix="/tickets", tags=["Tickets"])


@bookings_ticket_router.get(
    "/{booking_id}/ticket",
    status_code=200,
    responses={
        200: {"content": {"application/pdf": {}}},
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def download_booking_ticket(
    booking_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    ticket_service: Annotated[TicketService, Depends(get_ticket_service)],
) -> Response:
    """Download an on-demand PDF e-ticket for an owned confirmed booking."""
    filename, pdf_bytes = ticket_service.generate_ticket_pdf(
        booking_id=booking_id,
        user_id=current_user.id,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@tickets_verify_router.post(
    "/verify",
    status_code=200,
    response_model=SuccessResponse[TicketVerificationResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def verify_ticket(
    payload: VerifyTicketRequest,
    _: Annotated[User, Depends(require_admin)],
    ticket_service: Annotated[TicketService, Depends(get_ticket_service)],
) -> SuccessResponse[TicketVerificationResponse]:
    """Verify a signed QR ticket token against live booking state (Administrator only)."""
    result = ticket_service.verify_ticket_token(payload.token)
    return SuccessResponse(data=result)
