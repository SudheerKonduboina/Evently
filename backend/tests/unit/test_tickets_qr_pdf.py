"""Unit tests for HMAC QR signing, QR PNG generation, ReportLab PDF, and TicketService.

AI-assisted test specification reviewed against Part 3 Section 6.
"""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from pypdf import PdfReader

from app.core.constants import BookingStatus
from app.exceptions.domain import BookingNotFoundError, TicketNotAvailableError
from app.infrastructure.pdf.reportlab_renderer import ReportLabTicketRenderer
from app.infrastructure.qr.generator import QrCodePngGenerator
from app.infrastructure.qr.signer import HmacTicketSigner
from app.modules.bookings.models import Booking
from app.modules.events.models import Event
from app.modules.tickets.schemas import TicketDocumentData
from app.modules.tickets.service import TicketService
from app.modules.users.models import User
from tests.factories.fakes import (
    FakeBookingRepository,
    FakeClock,
    FakeEventRepository,
    FakeMediaRepository,
    FakeUserRepository,
    build_test_settings,
)


@pytest.mark.unit
def test_hmac_ticket_signer_validates_authentic_tokens_and_rejects_tampering() -> None:
    settings = build_test_settings()
    signer = HmacTicketSigner(settings=settings)
    booking_id = uuid4()

    token = signer.sign(booking_id)
    assert signer.verify(token) == booking_id

    parts = token.split(".")
    assert len(parts) == 3
    assert parts[0] == settings.ticket_token_version

    # Modified booking ID
    tampered_id = f"{parts[0]}.{uuid4()}.{parts[2]}"
    assert signer.verify(tampered_id) is None

    # Modified signature
    tampered_sig = f"{parts[0]}.{parts[1]}.{'A' * len(parts[2])}"
    assert signer.verify(tampered_sig) is None

    # Unsupported version, malformed, empty, oversized
    assert signer.verify("") is None
    assert signer.verify("v2." + str(booking_id) + "." + parts[2]) is None
    assert signer.verify("malformed-token") is None
    assert signer.verify("x" * 1024) is None

    # Different secret rejects token
    other_signer = HmacTicketSigner(
        settings=build_test_settings(
            ticket_signing_secret="completely-different-secret-key-at-least-48-chars"
        )
    )
    assert other_signer.verify(token) is None


@pytest.mark.unit
def test_qr_generator_produces_valid_square_png_bytes() -> None:
    generator = QrCodePngGenerator()
    png_bytes = generator.generate("v1.550e8400-e29b-41d4-a716-446655440000.sig")

    with Image.open(BytesIO(png_bytes)) as img:
        assert img.format == "PNG"
        assert img.width == img.height
        assert img.width >= 100


@pytest.mark.unit
def test_reportlab_renderer_outputs_valid_pdf_and_escapes_markup() -> None:
    settings = build_test_settings()
    qr_gen = QrCodePngGenerator()
    renderer = ReportLabTicketRenderer(app_name=settings.app_name, qr_generator=qr_gen)
    clock = FakeClock()

    ticket = TicketDocumentData(
        booking_reference="BKG-8F2K9M4P7X",
        event_code="TECH-2027-001",
        event_name="Tech <script> & Summit",
        event_category="conference",
        event_venue="Hyderabad <Centre>",
        event_datetime=clock.now() + timedelta(days=5),
        customer_name="Alex & Morgan",
        ticket_quantity=2,
        unit_price=Decimal("1499.00"),
        total_price=Decimal("2998.00"),
        currency="INR",
        booked_at=clock.now(),
        booking_status="confirmed",
        qr_payload="http://localhost:5173/admin/tickets/verify?token=v1.abc.def",
        event_image_bytes=None,
    )

    pdf_bytes = renderer.render(ticket)
    reader = PdfReader(BytesIO(pdf_bytes))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)

    assert "BKG-8F2K9M4P7X" in extracted
    assert "TECH-2027-001" in extracted
    assert "Tech <script> & Summit" in extracted
    assert "Alex & Morgan" in extracted
    assert "2,998.00" in extracted


@pytest.mark.unit
def test_ticket_service_enforces_ownership_cancellation_and_verification() -> None:
    settings = build_test_settings()
    clock = FakeClock()
    booking_repo = FakeBookingRepository()
    event_repo = FakeEventRepository()
    user_repo = FakeUserRepository()
    media_repo = FakeMediaRepository()
    signer = HmacTicketSigner(settings=settings)
    qr_gen = QrCodePngGenerator()
    renderer = ReportLabTicketRenderer(app_name=settings.app_name, qr_generator=qr_gen)

    owner_id = uuid4()
    other_id = uuid4()
    user_repo.add(
        User(
            id=owner_id,
            name="Alice",
            email="alice@example.com",
            password_hash="stub",
            role="user",
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    event = Event(
        id=uuid4(),
        event_code="EVT-001",
        name="Summit",
        description=None,
        venue="Hall",
        category="conference",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("500.00"),
        total_capacity=50,
        seats_available=48,
        media_id=None,
        created_by=uuid4(),
        created_at=clock.now(),
        updated_at=clock.now(),
        deleted_at=None,
    )
    event_repo.add(event)

    booking = Booking(
        id=uuid4(),
        booking_reference="BKG-1234567890",
        user_id=owner_id,
        event_id=event.id,
        tickets=2,
        unit_price=Decimal("500.00"),
        total_price=Decimal("1000.00"),
        currency="INR",
        status=BookingStatus.CONFIRMED.value,
        booked_at=clock.now(),
        cancelled_at=None,
        created_at=clock.now(),
        updated_at=clock.now(),
    )
    booking_repo.add(booking)

    service = TicketService(
        booking_repository=booking_repo,
        event_repository=event_repo,
        user_repository=user_repo,
        media_repository=media_repo,
        media_storage=None,
        ticket_signer=signer,
        pdf_renderer=renderer,
        clock=clock,
        settings=settings,
    )

    filename, pdf_bytes = service.generate_ticket_pdf(booking_id=booking.id, user_id=owner_id)
    assert filename == "ticket-BKG-1234567890.pdf"
    assert pdf_bytes.startswith(b"%PDF")

    with pytest.raises(BookingNotFoundError):
        service.generate_ticket_pdf(booking_id=booking.id, user_id=other_id)

    token = signer.sign(booking.id)
    verified = service.verify_ticket_token(token)
    assert verified.is_valid is True
    assert verified.verification_status == "confirmed"

    # Cancellation immediately invalidates both download and QR verification
    booking.status = BookingStatus.CANCELLED.value
    booking.cancelled_at = clock.now()

    with pytest.raises(TicketNotAvailableError):
        service.generate_ticket_pdf(booking_id=booking.id, user_id=owner_id)

    cancelled_verify = service.verify_ticket_token(token)
    assert cancelled_verify.is_valid is False
    assert cancelled_verify.verification_status == "cancelled"


@pytest.mark.unit
def test_reportlab_renderer_supports_unicode_rupee_and_long_wrapped_text() -> None:
    settings = build_test_settings()
    renderer = ReportLabTicketRenderer(
        app_name=settings.app_name,
        qr_generator=QrCodePngGenerator(),
    )
    clock = FakeClock()
    long_name = "International Cloud Native & Distributed Systems Architecture Symposium 2027 " * 2
    long_venue = "Hyderabad International Convention Centre Hall B & Exhibition Pavilion East Wing"

    ticket = TicketDocumentData(
        booking_reference="BKG-UNICODE01",
        event_code="UNI-2027",
        event_name=long_name.strip(),
        event_category="conference",
        event_venue=long_venue,
        event_datetime=clock.now() + timedelta(days=3),
        customer_name="María ₹ Sharma — José",
        ticket_quantity=4,
        unit_price=Decimal("1499.00"),
        total_price=Decimal("5996.00"),
        currency="INR",
        booked_at=clock.now(),
        booking_status="confirmed",
        qr_payload="http://localhost:5173/admin/verify?token=v1.abc.def",
        event_image_bytes=None,
    )

    pdf_bytes = renderer.render(ticket)
    reader = PdfReader(BytesIO(pdf_bytes))
    extracted = "\n".join(page.extract_text() or "" for page in reader.pages)

    assert "₹" in extracted
    assert "María" in extracted
    assert "BKG-UNICODE01" in extracted
    assert len(reader.pages[0].images) == 1


@pytest.mark.unit
def test_ticket_service_encodes_canonical_verify_route_and_extracts_qr_url_tokens() -> None:
    settings = build_test_settings()
    clock = FakeClock()
    booking_repo = FakeBookingRepository()
    event_repo = FakeEventRepository()
    user_repo = FakeUserRepository()
    media_repo = FakeMediaRepository()
    signer = HmacTicketSigner(settings=settings)
    qr_gen = QrCodePngGenerator()
    renderer = ReportLabTicketRenderer(app_name=settings.app_name, qr_generator=qr_gen)

    owner_id = uuid4()
    user_repo.add(
        User(
            id=owner_id,
            name="Alice",
            email="alice@example.com",
            password_hash="stub",
            role="user",
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    event = Event(
        id=uuid4(),
        event_code="QR-CANON-01",
        name="Canonical QR Event",
        description=None,
        venue="Auditorium",
        category="conference",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("500.00"),
        total_capacity=50,
        seats_available=48,
        media_id=None,
        created_by=uuid4(),
        created_at=clock.now(),
        updated_at=clock.now(),
        deleted_at=None,
    )
    event_repo.add(event)
    booking = Booking(
        id=uuid4(),
        booking_reference="BKG-CANON0001",
        user_id=owner_id,
        event_id=event.id,
        tickets=2,
        unit_price=Decimal("500.00"),
        total_price=Decimal("1000.00"),
        currency="INR",
        status=BookingStatus.CONFIRMED.value,
        booked_at=clock.now(),
        cancelled_at=None,
        created_at=clock.now(),
        updated_at=clock.now(),
    )
    booking_repo.add(booking)

    service = TicketService(
        booking_repository=booking_repo,
        event_repository=event_repo,
        user_repository=user_repo,
        media_repository=media_repo,
        media_storage=None,
        ticket_signer=signer,
        pdf_renderer=renderer,
        clock=clock,
        settings=settings,
    )

    _, pdf_bytes = service.generate_ticket_pdf(booking_id=booking.id, user_id=owner_id)
    signed_token = signer.sign(booking.id)
    expected_qr_url = f"{settings.frontend_base_url}/admin/verify?token={signed_token}"
    expected_qr_pixels = list(
        Image.open(BytesIO(qr_gen.generate(expected_qr_url))).convert("L").getdata()
    )

    extracted_qr = PdfReader(BytesIO(pdf_bytes)).pages[0].images[-1]
    actual_qr_pixels = list(Image.open(BytesIO(extracted_qr.data)).convert("L").getdata())
    assert actual_qr_pixels == expected_qr_pixels

    verified_from_url = service.verify_ticket_token(expected_qr_url)
    assert verified_from_url.is_valid is True
    assert verified_from_url.booking_reference == "BKG-CANON0001"


@pytest.mark.unit
def test_qr_signer_rejects_non_canonical_uuid_and_empty_qr_payload() -> None:
    signer = HmacTicketSigner(settings=build_test_settings())
    booking_id = uuid4()
    valid = signer.sign(booking_id)
    version, raw_id, sig = valid.split(".")
    assert signer.verify(f"{version}.{raw_id.upper()}.{sig}") is None

    with pytest.raises(ValueError):
        QrCodePngGenerator().generate("   ")
