"""Strict request and response schemas for booking and cancellation endpoints."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CreateBookingRequest(BaseModel):
    """Strict ticket booking request forbidding client-controlled prices or owners."""

    model_config = ConfigDict(extra="forbid")

    tickets: int = Field(strict=True, ge=1, le=1_000_000)


class BookingResponse(BaseModel):
    """Confirmed or cancelled booking details preserving historical pricing."""

    id: UUID
    booking_reference: str
    event_id: UUID
    event_code: str
    event_name: str
    event_venue: str
    event_datetime: datetime
    event_thumbnail_url: str | None
    tickets: int
    unit_price: Decimal
    total_price: Decimal
    currency: str
    status: str
    booked_at: datetime
    cancelled_at: datetime | None
    can_cancel: bool
    can_download_ticket: bool
    event_has_started: bool
    ticket_download_url: str | None


class CancelBookingResponse(BaseModel):
    """Response returned after atomic booking cancellation and seat restoration."""

    id: UUID
    booking_reference: str
    status: str
    tickets_restored: int
    cancelled_at: datetime
    can_cancel: bool
    can_download_ticket: bool
