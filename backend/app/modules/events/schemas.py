"""Strict request and response schemas for event management endpoints."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import (
    MAX_EVENT_CODE_LENGTH,
    MAX_EVENT_DESCRIPTION_LENGTH,
    MAX_EVENT_NAME_LENGTH,
    MAX_EVENT_VENUE_LENGTH,
    EventCategory,
)


def _validate_tz_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Event datetime must include timezone information.")
    return value


def _validate_non_empty(value: str, field_name: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ValueError(f"{field_name} must not be empty.")
    return trimmed


class EventCreateRequest(BaseModel):
    """Administrator payload for creating an upcoming event."""

    model_config = ConfigDict(extra="forbid")

    event_code: str = Field(min_length=1, max_length=MAX_EVENT_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_EVENT_NAME_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_EVENT_DESCRIPTION_LENGTH)
    venue: str = Field(min_length=1, max_length=MAX_EVENT_VENUE_LENGTH)
    category: EventCategory
    event_datetime: datetime
    ticket_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    seats_available: int = Field(strict=True, ge=0, le=10_000_000)
    media_id: UUID | None = None

    @field_validator("event_code")
    @classmethod
    def check_event_code(cls, value: str) -> str:
        return _validate_non_empty(value, "Event code")

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return _validate_non_empty(value, "Event name")

    @field_validator("venue")
    @classmethod
    def check_venue(cls, value: str) -> str:
        return _validate_non_empty(value, "Venue")

    @field_validator("event_datetime")
    @classmethod
    def check_tz(cls, value: datetime) -> datetime:
        return _validate_tz_aware(value)


class EventUpdateRequest(BaseModel):
    """Administrator payload for replacing event metadata without overwriting inventory."""

    model_config = ConfigDict(extra="forbid")

    event_code: str = Field(min_length=1, max_length=MAX_EVENT_CODE_LENGTH)
    name: str = Field(min_length=1, max_length=MAX_EVENT_NAME_LENGTH)
    description: str | None = Field(default=None, max_length=MAX_EVENT_DESCRIPTION_LENGTH)
    venue: str = Field(min_length=1, max_length=MAX_EVENT_VENUE_LENGTH)
    category: EventCategory
    event_datetime: datetime
    ticket_price: Decimal = Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    media_id: UUID | None = None

    @field_validator("event_code")
    @classmethod
    def check_event_code(cls, value: str) -> str:
        return _validate_non_empty(value, "Event code")

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return _validate_non_empty(value, "Event name")

    @field_validator("venue")
    @classmethod
    def check_venue(cls, value: str) -> str:
        return _validate_non_empty(value, "Venue")

    @field_validator("event_datetime")
    @classmethod
    def check_tz(cls, value: datetime) -> datetime:
        return _validate_tz_aware(value)


class AddSeatsRequest(BaseModel):
    """Strict integer seat-addition payload for POST /api/events/{id}/add-seats."""

    model_config = ConfigDict(extra="forbid")

    seats: int = Field(strict=True, ge=1, le=1_000_000)


class EventResponse(BaseModel):
    """Standard event representation returned across listing, search, and detail endpoints."""

    id: UUID
    event_code: str
    name: str
    description: str | None
    venue: str
    category: str
    event_datetime: datetime
    ticket_price: Decimal
    total_capacity: int
    seats_available: int
    status: str
    is_bookable: bool
    media_id: UUID | None
    image_url: str | None
    thumbnail_url: str | None
    created_at: datetime
    updated_at: datetime


class AddSeatsResponse(BaseModel):
    """Response data returned after atomically increasing event capacity."""

    event_id: UUID
    seats_added: int
    total_capacity: int
    seats_available: int
