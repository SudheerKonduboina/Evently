"""Unit tests for exceptions, response envelopes, sanitization, logging, and rate limiting.

AI-assisted test specification reviewed against Part 3 Section 9.
"""

import json
import logging

import pytest

from app.core.logging import StructuredJsonFormatter, configure_logging, sanitize_log_value
from app.exceptions.base import ApplicationError
from app.exceptions.domain import (
    AuthenticationRequiredError,
    BookingAlreadyCancelledError,
    BookingNotFoundError,
    CancellationNotAllowedError,
    ConcurrencyConflictError,
    DatabaseUnavailableError,
    DuplicateEventCodeError,
    EmailAlreadyExistsError,
    EventAlreadyStartedError,
    EventHasActiveBookingsError,
    EventNotFoundError,
    FileTooLargeError,
    IdempotencyConflictError,
    InsufficientSeatsError,
    InvalidCredentialsError,
    InvalidTokenError,
    MediaNotFoundError,
    MediaStorageError,
    PermissionDeniedError,
    RateLimitExceededError,
    TicketGenerationError,
    TicketNotAvailableError,
    TokenExpiredError,
    UnsupportedImageFormatError,
)
from app.exceptions.handlers import ERROR_STATUS_MAP
from app.middleware.rate_limit import InMemoryRateLimiter
from app.schemas.errors import ErrorDetail, ErrorInformation, ErrorResponse
from app.utils.sensitive_data import mask_email


class _FakeClock:
    def __init__(self, initial: float = 1000.0) -> None:
        self._now = initial

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += seconds


@pytest.mark.unit
def test_all_domain_exceptions_have_http_status_mappings() -> None:
    expected_mappings = [
        (EventNotFoundError, 404),
        (BookingNotFoundError, 404),
        (MediaNotFoundError, 404),
        (DuplicateEventCodeError, 409),
        (EmailAlreadyExistsError, 409),
        (InsufficientSeatsError, 409),
        (EventAlreadyStartedError, 409),
        (BookingAlreadyCancelledError, 409),
        (CancellationNotAllowedError, 409),
        (EventHasActiveBookingsError, 409),
        (TicketNotAvailableError, 409),
        (IdempotencyConflictError, 409),
        (ConcurrencyConflictError, 409),
        (AuthenticationRequiredError, 401),
        (InvalidCredentialsError, 401),
        (TokenExpiredError, 401),
        (InvalidTokenError, 401),
        (PermissionDeniedError, 403),
        (FileTooLargeError, 413),
        (UnsupportedImageFormatError, 415),
        (RateLimitExceededError, 429),
        (DatabaseUnavailableError, 503),
        (MediaStorageError, 500),
        (TicketGenerationError, 500),
    ]

    for exc_cls, expected_status in expected_mappings:
        instance = exc_cls()
        assert isinstance(instance, ApplicationError)
        assert ERROR_STATUS_MAP[instance.code] == expected_status
        assert instance.public_message


@pytest.mark.unit
def test_error_response_does_not_share_mutable_defaults() -> None:
    first = ErrorResponse(error=ErrorInformation(code="A", message="First"))
    second = ErrorResponse(error=ErrorInformation(code="B", message="Second"))

    first.error.details.append(ErrorDetail(field="tickets", message="Invalid"))

    assert second.error.details == []


@pytest.mark.unit
def test_mask_email_and_sanitize_log_value_prevent_leakage_and_injection() -> None:
    assert mask_email("customer@example.com") == "c***@example.com"
    assert mask_email("invalid-email") == "[REDACTED]"

    malicious = "Summit\r\nFAKE_LOG_ENTRY=admin\x00"
    sanitized = sanitize_log_value(malicious)
    assert "\r" not in sanitized
    assert "\n" not in sanitized
    assert "\x00" not in sanitized


@pytest.mark.unit
def test_structured_json_formatter_serializes_allowlisted_fields() -> None:
    formatter = StructuredJsonFormatter(service_name="event-booking-api")
    record = logging.LogRecord(
        name="app.bookings",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Booking confirmed",
        args=(),
        exc_info=None,
    )
    record.event = "BOOKING_CREATED"
    record.request_id = "req-123"
    record.user_id = "user-1"

    parsed = json.loads(formatter.format(record))
    assert parsed["service"] == "event-booking-api"
    assert parsed["event"] == "BOOKING_CREATED"
    assert parsed["request_id"] == "req-123"
    assert parsed["user_id"] == "user-1"


@pytest.mark.unit
def test_rate_limiter_enforces_limit_isolates_keys_and_recovers_after_window() -> None:
    clock = _FakeClock(initial=100.0)
    limiter = InMemoryRateLimiter(clock=clock.now, max_entries=100)

    for _ in range(3):
        allowed, retry_after = limiter.check("login:user-a", limit=3, window_seconds=60)
        assert allowed is True
        assert retry_after == 0

    allowed, retry_after = limiter.check("login:user-a", limit=3, window_seconds=60)
    assert allowed is False
    assert 1 <= retry_after <= 60

    other_allowed, _ = limiter.check("login:user-b", limit=3, window_seconds=60)
    assert other_allowed is True

    clock.advance(61.0)
    recovered, _ = limiter.check("login:user-a", limit=3, window_seconds=60)
    assert recovered is True


@pytest.mark.unit
def test_rate_limiter_evicts_entries_when_bounded_and_logging_supports_console() -> None:
    clock = _FakeClock(initial=100.0)
    limiter = InMemoryRateLimiter(clock=clock.now, max_entries=2)

    assert limiter.check("k1", limit=2, window_seconds=60) == (True, 0)
    assert limiter.check("k2", limit=2, window_seconds=60) == (True, 0)
    # 3rd key forces eviction of oldest key while keeping storage bounded <= max_entries
    assert limiter.check("k3", limit=2, window_seconds=60) == (True, 0)
    assert len(limiter._buckets) == 2

    # Empty bucket entry cleanup branch
    limiter._buckets["k3"].clear()
    assert limiter.check("k4", limit=2, window_seconds=60) == (True, 0)
    assert "k3" not in limiter._buckets

    configure_logging(level="INFO", log_format="console")
    configure_logging(level="INFO", log_format="json")
