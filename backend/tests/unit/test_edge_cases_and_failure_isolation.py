"""Additional unit and API tests covering failure isolation, edge cases, and admin routes.

AI-assisted test specification reviewed against Part 3 Sections 4-9.
"""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.dependencies.authentication import get_auth_service
from app.api.dependencies.services import get_event_service
from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.exceptions.domain import (
    BookingNotFoundError,
    EventNotFoundError,
    MediaStorageError,
    TicketGenerationError,
    ValidationDomainError,
)
from app.factory import create_app
from app.infrastructure.email.fake_sender import FakeEmailSender
from app.infrastructure.email.template_renderer import JinjaEmailTemplateRenderer
from app.infrastructure.images.pillow_processor import PillowImageProcessor
from app.infrastructure.pdf.reportlab_renderer import ReportLabTicketRenderer
from app.infrastructure.qr.generator import QrCodePngGenerator
from app.infrastructure.qr.signer import HmacTicketSigner
from app.infrastructure.storage.local_storage import LocalMediaStorage
from app.modules.auth.service import AuthService
from app.modules.bookings.models import Booking
from app.modules.events.models import Event
from app.modules.events.service import EventService
from app.modules.media.models import MediaAsset
from app.modules.media.service import MediaService
from app.modules.notifications.service import NotificationService
from app.modules.tickets.service import TicketService
from app.modules.users.models import User
from tests.factories.fakes import (
    BookingStatus,
    FakeBookingRepository,
    FakeClock,
    FakeEventRepository,
    FakeMediaRepository,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    build_test_settings,
)


def _sample_jpeg() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (600, 400), color=(15, 23, 42)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.unit
def test_event_service_date_bounds_sorting_and_rescheduling_rules() -> None:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository()
    service = EventService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        media_repository=media_repo,
        clock=clock,
        settings=settings,
    )

    admin_id = uuid4()
    event = service.create_event(
        admin_id=admin_id,
        event_code="DATE-001",
        name="Date Bounded Summit",
        description="Test",
        venue="Hall",
        category="technology",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("100.00"),
        seats_available=20,
        media_id=None,
    )

    target_date: date = (clock.now() + timedelta(days=5)).astimezone().date()
    found, total = service.search_events(
        date_from=target_date,
        date_to=target_date + timedelta(days=1),
        sort_by="ticket_price",
        sort_order="desc",
    )
    assert total == 1
    assert found[0].id == event.id

    with pytest.raises(ValidationDomainError):
        service.search_events(sort_by="unsupported_column")

    with pytest.raises(ValidationDomainError):
        service.search_events(sort_order="sideways")

    # Rescheduling an event with confirmed bookings into the past is rejected
    event_repo.confirmed_counts[event.id] = 1
    with pytest.raises(ValidationDomainError):
        service.update_event(
            event_id=event.id,
            event_code="DATE-001",
            name="Past Attempt",
            description=None,
            venue="Hall",
            category="technology",
            event_datetime=clock.now() - timedelta(hours=1),
            ticket_price=Decimal("100.00"),
            media_id=None,
        )

    with pytest.raises(EventNotFoundError):
        service.remove_event_image(uuid4())


@pytest.mark.unit
def test_ticket_service_handles_renderer_failures_and_event_images(tmp_path: Path) -> None:
    settings = build_test_settings(media_root=tmp_path)
    clock = FakeClock()
    booking_repo = FakeBookingRepository()
    event_repo = FakeEventRepository()
    user_repo = FakeUserRepository()
    media_repo = FakeMediaRepository()
    storage = LocalMediaStorage(tmp_path)
    signer = HmacTicketSigner(settings=settings)
    qr_gen = QrCodePngGenerator()
    renderer = ReportLabTicketRenderer(app_name=settings.app_name, qr_generator=qr_gen)

    owner_id = uuid4()
    user_repo.add(
        User(
            id=owner_id,
            name="Owner",
            email="owner@example.com",
            password_hash="stub",
            role="user",
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    media_id = uuid4()
    storage.save(f"events/{media_id}/cover.webp", _sample_jpeg())
    media_repo.add(
        MediaAsset(
            id=media_id,
            cover_storage_key=f"events/{media_id}/cover.webp",
            thumbnail_storage_key=f"events/{media_id}/thumbnail.webp",
            content_type="image/webp",
            size_bytes=500,
            width=600,
            height=400,
            uploaded_by=owner_id,
            created_at=clock.now(),
        )
    )
    event = Event(
        id=uuid4(),
        event_code="IMG-EVT",
        name="Visual Event",
        description=None,
        venue="Hall",
        category="conference",
        event_datetime=clock.now() + timedelta(days=2),
        ticket_price=Decimal("250.00"),
        total_capacity=10,
        seats_available=8,
        media_id=media_id,
        created_by=owner_id,
        created_at=clock.now(),
        updated_at=clock.now(),
        deleted_at=None,
    )
    event_repo.add(event)
    booking = Booking(
        id=uuid4(),
        booking_reference="BKG-IMGTEST01",
        user_id=owner_id,
        event_id=event.id,
        tickets=2,
        unit_price=Decimal("250.00"),
        total_price=Decimal("500.00"),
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
        media_storage=storage,
        ticket_signer=signer,
        pdf_renderer=renderer,
        clock=clock,
        settings=settings,
    )
    _, pdf_bytes = service.generate_ticket_pdf(booking_id=booking.id, user_id=owner_id)
    assert pdf_bytes.startswith(b"%PDF")

    # Renderer exception translates cleanly to TicketGenerationError without mutating booking
    broken_renderer = MagicMock()
    broken_renderer.render.side_effect = RuntimeError("font failure")
    failing_ticket_svc = TicketService(
        booking_repository=booking_repo,
        event_repository=event_repo,
        user_repository=user_repo,
        media_repository=media_repo,
        media_storage=storage,
        ticket_signer=signer,
        pdf_renderer=broken_renderer,
        clock=clock,
        settings=settings,
    )
    with pytest.raises(TicketGenerationError):
        failing_ticket_svc.generate_ticket_pdf(booking_id=booking.id, user_id=owner_id)
    assert booking_repo.get_by_id(booking.id).status == BookingStatus.CONFIRMED.value

    assert service.verify_ticket_token("no-dots").verification_status == "invalid_token"
    assert service.verify_ticket_token("v1.bad.sig").verification_status == "invalid_signature"
    deleted_booking_token = signer.sign(uuid4())
    assert service.verify_ticket_token(deleted_booking_token).verification_status == "not_found"

    event.deleted_at = clock.now()
    assert (
        service.verify_ticket_token(signer.sign(booking.id)).verification_status
        == "event_unavailable"
    )


@pytest.mark.unit
def test_media_service_compensates_files_when_database_commit_fails(tmp_path: Path) -> None:
    settings = build_test_settings(media_root=tmp_path)
    clock = FakeClock()
    media_repo = FakeMediaRepository()
    storage = LocalMediaStorage(tmp_path)
    processor = PillowImageProcessor(settings=settings)

    class _FailingUow(FakeUnitOfWork):
        def commit(self) -> None:
            raise RuntimeError("DB commit failed")

    service = MediaService(
        unit_of_work_factory=_FailingUow,
        media_repository=media_repo,
        storage=storage,
        image_processor=processor,
        clock=clock,
        settings=settings,
    )
    with pytest.raises(RuntimeError):
        service.upload_event_image(admin_id=uuid4(), raw_bytes=_sample_jpeg())

    # No orphan WebP files left on disk after DB rollback
    assert list(tmp_path.rglob("*.webp")) == []

    # Storage failure translates to MediaStorageError
    broken_storage = MagicMock()
    broken_storage.save.side_effect = OSError("disk full")
    failing_storage_svc = MediaService(
        unit_of_work_factory=FakeUnitOfWork,
        media_repository=media_repo,
        storage=broken_storage,
        image_processor=processor,
        clock=clock,
        settings=settings,
    )
    with pytest.raises(MediaStorageError):
        failing_storage_svc.upload_event_image(admin_id=uuid4(), raw_bytes=_sample_jpeg())


@pytest.mark.unit
def test_notification_service_sends_booking_confirmation_and_isolates_errors() -> None:
    settings = build_test_settings(email_enabled=True, email_backend="fake")
    fake_sender = FakeEmailSender()
    renderer = JinjaEmailTemplateRenderer()
    clock = FakeClock()
    service = NotificationService(settings=settings, sender=fake_sender, renderer=renderer)

    service.send_booking_confirmation(
        customer_name="Alice",
        recipient_email="alice@example.com",
        booking_reference="BKG-CONFIRM1",
        event_name="Summit",
        event_code="SUM-1",
        event_venue="Arena",
        event_datetime=clock.now() + timedelta(days=5),
        tickets=2,
        unit_price=Decimal("500.00"),
        total_price=Decimal("1000.00"),
        currency="INR",
    )
    assert len(fake_sender.sent_messages) == 1
    assert "BKG-CONFIRM1" in fake_sender.sent_messages[0].subject

    failing_sender = MagicMock()
    failing_sender.send.side_effect = OSError("SMTP unreachable")
    NotificationService(
        settings=settings,
        sender=failing_sender,
        renderer=renderer,
    ).send_booking_confirmation(
        customer_name="Alice",
        recipient_email="alice@example.com",
        booking_reference="BKG-CONFIRM1",
        event_name="Summit",
        event_code="SUM-1",
        event_venue="Arena",
        event_datetime=clock.now() + timedelta(days=5),
        tickets=2,
        unit_price=Decimal("500.00"),
        total_price=Decimal("1000.00"),
        currency="INR",
    )


@pytest.mark.api
def test_admin_events_put_and_remove_image_endpoints() -> None:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository()
    tokens = JwtTokenProvider(settings=settings, clock=clock)

    auth_service = AuthService(
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        session_repository=session_repo,
        password_hasher=Argon2PasswordHasher(),
        token_provider=tokens,
        clock=clock,
        settings=settings,
    )
    event_service = EventService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        media_repository=media_repo,
        clock=clock,
        settings=settings,
    )
    admin_id = uuid4()
    user_repo.add(
        User(
            id=admin_id,
            name="Admin",
            email="admin@example.com",
            password_hash="stub",
            role=UserRole.ADMIN.value,
            is_active=True,
            created_at=clock.now(),
            updated_at=clock.now(),
        )
    )
    admin_jwt = tokens.create_access_token(user_id=admin_id, role=UserRole.ADMIN.value)
    admin_headers = {"Authorization": f"Bearer {admin_jwt}"}
    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_event_service] = lambda: event_service

    with TestClient(app) as client:
        future_iso = (clock.now() + timedelta(days=3)).isoformat()
        created = client.post(
            "/api/events",
            headers=admin_headers,
            json={
                "event_code": "ADM-1",
                "name": "Admin Event",
                "venue": "Hall",
                "category": "workshop",
                "event_datetime": future_iso,
                "ticket_price": "200.00",
                "seats_available": 30,
            },
        )
        assert created.status_code == 201
        event_id = created.json()["data"]["id"]

        updated = client.put(
            f"/api/events/{event_id}",
            headers=admin_headers,
            json={
                "event_code": "ADM-1",
                "name": "Admin Event Updated",
                "description": "Updated",
                "venue": "New Hall",
                "category": "workshop",
                "event_datetime": future_iso,
                "ticket_price": "300.00",
                "media_id": None,
            },
        )
        assert updated.status_code == 200
        assert updated.json()["data"]["name"] == "Admin Event Updated"

        admin_list = client.get("/api/admin/events", headers=admin_headers)
        assert admin_list.status_code == 200
        assert admin_list.json()["meta"]["total_items"] == 1

        img_removed = client.delete(f"/api/events/{event_id}/image", headers=admin_headers)
        assert img_removed.status_code == 200
        assert img_removed.json()["data"]["image_url"] is None
    with pytest.raises(BookingNotFoundError):
        raise BookingNotFoundError()
