"""Request-scoped correlation context and injectable UTC clock abstraction."""

from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Protocol

request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)


class Clock(Protocol):
    """Protocol for injectable server time in domain services."""

    def now(self) -> datetime:
        """Return current timezone-aware UTC datetime."""
        ...


class UtcClock:
    """Default system clock returning timezone-aware UTC timestamps."""

    def now(self) -> datetime:
        return datetime.now(UTC)
