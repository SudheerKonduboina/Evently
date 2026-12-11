"""Ticket DTOs and verification API schemas."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True)
class TicketDocumentData:
    """Immutable rendering DTO passed to PDF infrastructure without ORM entities."""

    booking_reference: str
    event_code: str
    event_name: str
    event_category: str
    event_venue: str
    event_datetime: datetime
    customer_name: str
    ticket_quantity: int
    unit_price: Decimal
    total_price: Decimal
    currency: str
    booked_at: datetime
    booking_status: str
    qr_payload: str
    event_image_bytes: bytes | None = None


class VerifyTicketRequest(BaseModel):
    """Administrator payload for verifying a QR ticket token."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=512)


class TicketVerificationResponse(BaseModel):
    """Authoritative backend ticket verification evaluation."""

    is_valid: bool
    verification_status: str
    booking_reference: str | None = None
    event_name: str | None = None
    ticket_quantity: int | None = None
    event_datetime: datetime | None = None
    verified_at: datetime | None = None
    message: str | None = None
