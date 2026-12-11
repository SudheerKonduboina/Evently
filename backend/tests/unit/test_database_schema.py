"""Unit tests for ORM schema metadata, constraints, and UnitOfWork error translation.

AI-assisted test specification reviewed against Part 2 Section 3 and Part 3 Sections 9-10.
"""

from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from app.database.base import Base
from app.database.models import register_models
from app.database.unit_of_work import SqlAlchemyUnitOfWork, translate_database_error
from app.exceptions.domain import (
    ConcurrencyConflictError,
    DatabaseUnavailableError,
    DuplicateEventCodeError,
    EmailAlreadyExistsError,
)


@pytest.mark.unit
def test_all_core_tables_and_constraints_are_registered_in_metadata() -> None:
    register_models()
    table_names = set(Base.metadata.tables.keys())
    assert table_names == {
        "users",
        "refresh_sessions",
        "media_assets",
        "events",
        "bookings",
        "booking_idempotency_keys",
    }

    events_constraints = {c.name for c in Base.metadata.tables["events"].constraints if c.name}
    assert "uq_events_event_code" in events_constraints
    assert "ck_events_ticket_price_non_negative" in events_constraints
    assert "ck_events_capacity_non_negative" in events_constraints
    assert "ck_events_available_seats_non_negative" in events_constraints
    assert "ck_events_available_seats_within_capacity" in events_constraints

    bookings_constraints = {c.name for c in Base.metadata.tables["bookings"].constraints if c.name}
    assert "uq_bookings_reference" in bookings_constraints
    assert "ck_bookings_tickets_positive" in bookings_constraints
    assert "ck_bookings_total_matches_unit_times_tickets" in bookings_constraints
    assert "ck_bookings_cancelled_at_consistency" in bookings_constraints


@pytest.mark.unit
def test_translate_database_error_maps_known_constraints_safely() -> None:
    orig_email = MagicMock(sqlstate="23505", diag=MagicMock(constraint_name="uq_users_email"))
    exc_email = IntegrityError("INSERT", {}, orig_email)
    assert isinstance(translate_database_error(exc_email), EmailAlreadyExistsError)

    orig_event = MagicMock(sqlstate="23505", diag=MagicMock(constraint_name="uq_events_event_code"))
    exc_event = IntegrityError("INSERT", {}, orig_event)
    assert isinstance(translate_database_error(exc_event), DuplicateEventCodeError)

    orig_unknown = MagicMock(sqlstate="23505", diag=MagicMock(constraint_name="uq_other"))
    exc_unknown = IntegrityError("INSERT", {}, orig_unknown)
    assert type(translate_database_error(exc_unknown)) is IntegrityError

    exc_conn = OperationalError("SELECT 1", {}, Exception("connection refused"))
    assert isinstance(translate_database_error(exc_conn), DatabaseUnavailableError)


@pytest.mark.unit
def test_unit_of_work_rolls_back_on_exception_and_commits_on_success() -> None:
    session = MagicMock()
    uow = SqlAlchemyUnitOfWork(session)

    with uow:
        pass
    session.commit.assert_called_once()
    session.rollback.assert_not_called()

    session.reset_mock()
    with pytest.raises(RuntimeError), uow:
        raise RuntimeError("boom")
    session.rollback.assert_called_once()
    session.commit.assert_not_called()


@pytest.mark.unit
@pytest.mark.parametrize("sqlstate", ["40P01", "40001", "55P03"])
def test_translate_database_error_maps_lock_and_deadlock_sqlstates_to_conflict(
    sqlstate: str,
) -> None:
    orig = MagicMock(sqlstate=sqlstate, diag=MagicMock(constraint_name=None))
    exc = OperationalError("SELECT * FROM events FOR UPDATE", {}, orig)

    translated = translate_database_error(exc)

    assert isinstance(translated, ConcurrencyConflictError)
    assert translated.code == "CONCURRENCY_CONFLICT"


@pytest.mark.unit
def test_unit_of_work_translates_database_errors_raised_inside_block() -> None:
    session = MagicMock()
    uow = SqlAlchemyUnitOfWork(session)

    orig_deadlock = MagicMock(sqlstate="40P01", diag=MagicMock(constraint_name=None))
    exc_deadlock = OperationalError("SELECT 1 FOR UPDATE", {}, orig_deadlock)
    with pytest.raises(ConcurrencyConflictError), uow:
        raise exc_deadlock
    session.rollback.assert_called_once()
    session.commit.assert_not_called()

    session.reset_mock()
    orig_dup = MagicMock(sqlstate="23505", diag=MagicMock(constraint_name="uq_events_event_code"))
    exc_dup = IntegrityError("INSERT INTO events ...", {}, orig_dup)
    with pytest.raises(DuplicateEventCodeError), uow:
        raise exc_dup
    session.rollback.assert_called_once()
    session.commit.assert_not_called()


@pytest.mark.unit
def test_translate_database_error_fallback_message_and_commit_failure_translation() -> None:
    # Driver exposes constraint name in text message without diag.constraint_name
    orig_msg_only = RuntimeError('duplicate key value violates "uq_events_event_code"')
    exc_msg_only = IntegrityError("INSERT", {}, orig_msg_only)
    assert isinstance(translate_database_error(exc_msg_only), DuplicateEventCodeError)

    session = MagicMock()
    session.commit.side_effect = OperationalError("COMMIT", {}, RuntimeError("connection dropped"))
    uow = SqlAlchemyUnitOfWork(session)
    with pytest.raises(DatabaseUnavailableError), uow:
        pass
    session.rollback.assert_called_once()
