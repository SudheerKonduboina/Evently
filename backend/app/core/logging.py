"""Structured JSON logging configuration and log-injection sanitization."""

import json
import logging
import re
from datetime import UTC, datetime

from app.core.request_context import request_id_context

_CONTROL_CHARS_RE = re.compile(r"[\r\n\x00-\x1f\x7f]")
_MAX_LOG_FIELD_LENGTH = 512

_ALLOWLISTED_EXTRA_FIELDS = (
    "event",
    "request_id",
    "method",
    "route",
    "status_code",
    "duration_ms",
    "user_id",
    "event_id",
    "booking_id",
    "media_id",
    "ticket_quantity",
    "error_code",
    "exception_type",
    "outcome",
    "reason",
)


def sanitize_log_value(value: object) -> object:
    """Strip newlines and control characters to mitigate log injection."""
    if isinstance(value, str):
        cleaned = _CONTROL_CHARS_RE.sub(" ", value).strip()
        return cleaned[:_MAX_LOG_FIELD_LENGTH]
    return value


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with allowlisted fields."""

    def __init__(self, service_name: str = "event-booking-api") -> None:
        super().__init__()
        self._service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": self._service_name,
            "logger": record.name,
            "message": sanitize_log_value(record.getMessage()),
        }

        context_request_id = request_id_context.get()
        if context_request_id is not None:
            payload["request_id"] = context_request_id

        for field in _ALLOWLISTED_EXTRA_FIELDS:
            if hasattr(record, field):
                value = getattr(record, field)
                if value is not None:
                    payload[field] = sanitize_log_value(value)

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure root logger consistently for local development and tests."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        root_logger.addHandler(handler)

    formatter: logging.Formatter
    if log_format == "json":
        formatter = StructuredJsonFormatter()
    else:
        formatter = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")

    for handler in root_logger.handlers:
        handler.setFormatter(formatter)
