"""Service dependency factories for domain routers."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.images.pillow_processor import PillowImageProcessor
from app.infrastructure.pdf.reportlab_renderer import ReportLabTicketRenderer
from app.infrastructure.qr.generator import QrCodePngGenerator
from app.infrastructure.qr.signer import HmacTicketSigner
from app.infrastructure.storage.local_storage import LocalMediaStorage
from app.modules.bookings.repository import SqlAlchemyBookingRepository
from app.modules.bookings.service import BookingService
from app.modules.events.repository import SqlAlchemyEventRepository
from app.modules.events.service import EventService
from app.modules.media.repository import SqlAlchemyMediaRepository
from app.modules.media.service import MediaService
from app.modules.tickets.service import TicketService
from app.modules.users.repository import SqlAlchemyUserRepository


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


def get_media_service(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> MediaService:
    """Build a MediaService bound to configured local storage and Pillow processor."""
    settings = request.app.state.settings
    return MediaService(
        unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
        media_repository=SqlAlchemyMediaRepository(session),
        storage=LocalMediaStorage(settings.media_root),
        image_processor=PillowImageProcessor(settings=settings),
        clock=request.app.state.clock,
        settings=settings,
    )


def get_ticket_service(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> TicketService:
    """Build a TicketService coordinating QR signing and ReportLab PDF generation."""
    settings = request.app.state.settings
    qr_generator = QrCodePngGenerator()
    return TicketService(
        booking_repository=SqlAlchemyBookingRepository(session),
        event_repository=SqlAlchemyEventRepository(session),
        user_repository=SqlAlchemyUserRepository(session),
        media_repository=SqlAlchemyMediaRepository(session),
        media_storage=LocalMediaStorage(settings.media_root),
        ticket_signer=HmacTicketSigner(settings=settings),
        pdf_renderer=ReportLabTicketRenderer(
            app_name=settings.app_name,
            qr_generator=qr_generator,
        ),
        clock=request.app.state.clock,
        settings=settings,
    )
