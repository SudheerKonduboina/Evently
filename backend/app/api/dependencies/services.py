"""Service dependency factories for domain routers."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.modules.bookings.repository import SqlAlchemyBookingRepository
from app.modules.bookings.service import BookingService
from app.modules.events.repository import SqlAlchemyEventRepository
from app.modules.events.service import EventService
from app.modules.media.repository import SqlAlchemyMediaRepository


def get_event_service(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> EventService:
    """Build an EventService bound to the current request session."""
    return EventService(
        unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
        event_repository=SqlAlchemyEventRepository(session),
        media_repository=SqlAlchemyMediaRepository(session),
        clock=request.app.state.clock,
        settings=request.app.state.settings,
    )


def get_booking_service(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> BookingService:
    """Build a BookingService bound to the current request session."""
    return BookingService(
        unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
        event_repository=SqlAlchemyEventRepository(session),
        booking_repository=SqlAlchemyBookingRepository(session),
        clock=request.app.state.clock,
        settings=request.app.state.settings,
    )
