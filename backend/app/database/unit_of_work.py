"""Explicit Unit of Work and PostgreSQL exception translation."""

from types import TracebackType
from typing import Protocol

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.exceptions.domain import (
    DatabaseUnavailableError,
    DuplicateEventCodeError,
    EmailAlreadyExistsError,
    IdempotencyConflictError,
)

_UNIQUE_CONSTRAINT_MAP: dict[str, type[Exception]] = {
    "uq_users_email": EmailAlreadyExistsError,
    "uq_events_event_code": DuplicateEventCodeError,
    "uq_idempotency_scope": IdempotencyConflictError,
}


def translate_database_error(exc: Exception) -> Exception:
    """Translate known PostgreSQL constraints and connection failures to domain errors."""
    if isinstance(exc, OperationalError):
        return DatabaseUnavailableError()

    if isinstance(exc, IntegrityError):
        orig = getattr(exc, "orig", None)
        sqlstate = getattr(orig, "sqlstate", None)
        diag = getattr(orig, "diag", None)
        constraint_name = getattr(diag, "constraint_name", None)

        if sqlstate == "23505" and constraint_name in _UNIQUE_CONSTRAINT_MAP:
            return _UNIQUE_CONSTRAINT_MAP[constraint_name]()

        # Fallback constraint-name inspection if driver exposes message only
        raw_message = str(orig or "")
        for name, domain_exc in _UNIQUE_CONSTRAINT_MAP.items():
            if name in raw_message:
                return domain_exc()

    return exc


class UnitOfWork(Protocol):
    """Transaction boundary protocol owned by application services."""

    def __enter__(self) -> "UnitOfWork": ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def flush(self) -> None: ...


class SqlAlchemyUnitOfWork:
    """Synchronous SQLAlchemy transaction coordinator wrapping one Session."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def __enter__(self) -> "SqlAlchemyUnitOfWork":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            self.rollback()
            return
        try:
            self.commit()
        except (IntegrityError, OperationalError) as exc:
            self.rollback()
            translated = translate_database_error(exc)
            if translated is not exc:
                raise translated from exc
            raise

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    def flush(self) -> None:
        self.session.flush()
