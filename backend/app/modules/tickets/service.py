"""Application service coordinating ticket PDF generation and QR verification."""

import logging
from urllib.parse import parse_qs, urlparse
from uuid import UUID

from app.core.config import Settings
from app.core.constants import BookingStatus
from app.core.request_context import Clock
from app.exceptions.domain import (
    BookingNotFoundError,
    EventNotFoundError,
    TicketGenerationError,
    TicketNotAvailableError,
)
from app.infrastructure.pdf.reportlab_renderer import TicketPdfRenderer
from app.infrastructure.qr.signer import TicketSigner
from app.infrastructure.storage.local_storage import LocalMediaStorage
from app.modules.bookings.protocols import BookingRepositoryProtocol
from app.modules.events.protocols import EventRepositoryProtocol
from app.modules.media.protocols import MediaRepositoryProtocol
from app.modules.tickets.schemas import TicketDocumentData, TicketVerificationResponse
from app.modules.users.protocols import UserRepositoryProtocol

logger = logging.getLogger("app.tickets")


def _extract_ticket_token(raw_input: str) -> str:
    """Extract raw v1.<id>.<sig> token whether pasted directly or scanned as a verification URL."""
    cleaned = raw_input.strip()
    if not cleaned:
        return ""
    if "://" in cleaned or "?" in cleaned:
        parsed = urlparse(cleaned)
        token_values = parse_qs(parsed.query).get("token")
        if token_values:
            return token_values[0].strip()
    return cleaned


class TicketService:
    """Generates on-demand PDF e-tickets and verifies signed QR tokens against DB state."""

    def __init__(
        self,
        *,
        booking_repository: BookingRepositoryProtocol,
        event_repository: EventRepositoryProtocol,
        user_repository: UserRepositoryProtocol,
        media_repository: MediaRepositoryProtocol,
        media_storage: LocalMediaStorage | None,
        ticket_signer: TicketSigner,
        pdf_renderer: TicketPdfRenderer,
        clock: Clock,
        settings: Settings,
    ) -> None:
        self._booking_repo = booking_repository
        self._event_repo = event_repository
        self._user_repo = user_repository
        self._media_repo = media_repository
        self._media_storage = media_storage
        self._signer = ticket_signer
        self._renderer = pdf_renderer
        self._clock = clock
        self._settings = settings

    def generate_ticket_pdf(self, *, booking_id: UUID, user_id: UUID) -> tuple[str, bytes]:
        booking = self._booking_repo.get_by_id_and_owner(booking_id, user_id)
        if booking is None:
            logger.warning(
                "Unauthorized or missing ticket download",
                extra={
                    "event": "TICKET_DOWNLOAD_DENIED",
                    "booking_id": str(booking_id),
                    "user_id": str(user_id),
                },
            )
            raise BookingNotFoundError()

        if booking.status != BookingStatus.CONFIRMED.value:
            raise TicketNotAvailableError()

        event = self._event_repo.get_by_id(booking.event_id, include_deleted=True)
        if event is None:
            raise EventNotFoundError()

        user = self._user_repo.get_by_id(booking.user_id)
        customer_name = user.name if user is not None else "Guest"

        event_image_bytes: bytes | None = None
        if event.media_id and self._media_storage is not None:
            asset = self._media_repo.get_by_id(event.media_id)
            if asset is not None and self._media_storage.exists(asset.cover_storage_key):
                try:
                    event_image_bytes = self._media_storage.read(asset.cover_storage_key)
                except OSError:
                    event_image_bytes = None

        signed_token = self._signer.sign(booking.id)
        qr_url = f"{self._settings.frontend_base_url}/admin/verify?token={signed_token}"
        dto = TicketDocumentData(
            booking_reference=booking.booking_reference,
            event_code=event.event_code,
            event_name=event.name,
            event_category=event.category,
            event_venue=event.venue,
            event_datetime=event.event_datetime,
            customer_name=customer_name,
            ticket_quantity=booking.tickets,
            unit_price=booking.unit_price,
            total_price=booking.total_price,
            currency=booking.currency,
            booked_at=booking.booked_at,
            booking_status=booking.status,
            qr_payload=qr_url,
            event_image_bytes=event_image_bytes,
        )

        try:
            pdf_bytes = self._renderer.render(dto)
        except Exception as exc:
            logger.error(
                "PDF rendering failed",
                extra={
                    "event": "TICKET_GENERATION_FAILED",
                    "booking_id": str(booking.id),
                    "exception_type": type(exc).__name__,
                },
            )
            raise TicketGenerationError() from exc

        safe_ref = "".join(c for c in booking.booking_reference if c.isalnum() or c == "-")
        filename = f"ticket-{safe_ref}.pdf"
        logger.info(
            "Ticket PDF generated",
            extra={
                "event": "TICKET_GENERATED",
                "booking_id": str(booking.id),
                "user_id": str(user_id),
            },
        )
        return filename, pdf_bytes

    def verify_ticket_token(self, raw_token: str) -> TicketVerificationResponse:
        now = self._clock.now()
        token = _extract_ticket_token(raw_token)
        if not token or "." not in token:
            return TicketVerificationResponse(
                is_valid=False,
                verification_status="invalid_token",
                message="Ticket verification token format is invalid.",
            )

        booking_id = self._signer.verify(token)
        if booking_id is None:
            logger.warning(
                "Ticket signature rejected",
                extra={"event": "TICKET_SIGNATURE_REJECTED"},
            )
            return TicketVerificationResponse(
                is_valid=False,
                verification_status="invalid_signature",
                message="Ticket signature verification failed.",
            )

        booking = self._booking_repo.get_by_id(booking_id)
        if booking is None:
            return TicketVerificationResponse(
                is_valid=False,
                verification_status="not_found",
                message="No booking matches this verification token.",
            )

        if booking.status != BookingStatus.CONFIRMED.value:
            return TicketVerificationResponse(
                is_valid=False,
                verification_status="cancelled",
                booking_reference=booking.booking_reference,
                message="This booking has been cancelled.",
            )

        event = self._event_repo.get_by_id(booking.event_id, include_deleted=False)
        if event is None:
            return TicketVerificationResponse(
                is_valid=False,
                verification_status="event_unavailable",
                booking_reference=booking.booking_reference,
                message="The associated event is unavailable.",
            )

        logger.info(
            "Ticket verification completed",
            extra={
                "event": "TICKET_VERIFICATION_COMPLETED",
                "booking_id": str(booking.id),
            },
        )
        return TicketVerificationResponse(
            is_valid=True,
            verification_status="confirmed",
            booking_reference=booking.booking_reference,
            event_name=event.name,
            ticket_quantity=booking.tickets,
            event_datetime=event.event_datetime,
            verified_at=now,
        )
