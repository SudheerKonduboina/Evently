"""API and security tests for ticket PDF download, QR verification, and media uploads.

AI-assisted test specification reviewed against Part 3 Sections 6 and 8.
"""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader

from app.api.dependencies.authentication import get_auth_service
from app.api.dependencies.services import (
    get_booking_service,
    get_event_service,
    get_media_service,
    get_ticket_service,
)
from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.factory import create_app
from app.infrastructure.images.pillow_processor import PillowImageProcessor
from app.infrastructure.pdf.reportlab_renderer import ReportLabTicketRenderer
from app.infrastructure.qr.generator import QrCodePngGenerator
from app.infrastructure.qr.signer import HmacTicketSigner
from app.infrastructure.storage.local_storage import LocalMediaStorage
from app.modules.auth.service import AuthService
from app.modules.bookings.service import BookingService
from app.modules.events.models import Event
from app.modules.events.service import EventService
from app.modules.media.service import MediaService
from app.modules.tickets.service import TicketService
from app.modules.users.models import User
from tests.factories.fakes import (
    FakeBookingRepository,
    FakeClock,
    FakeEventRepository,
    FakeMediaRepository,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    build_test_settings,
)


def _jpeg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (800, 450), color=(37, 99, 235)).save(buf, format="JPEG")
    return buf.getvalue()


def _setup_media_ticket_client(
    tmp_path: Path,
) -> tuple[TestClient, str, str, str, Event, HmacTicketSigner]:
    settings = build_test_settings(media_root=tmp_path)
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository(event_repo=event_repo)
    booking_repo = FakeBookingRepository()
    hasher = Argon2PasswordHasher()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    storage = LocalMediaStorage(tmp_path)
    processor = PillowImageProcessor(settings=settings)
    signer = HmacTicketSigner(settings=settings)
    qr_gen = QrCodePngGenerator()
    pdf_renderer = ReportLabTicketRenderer(app_name=settings.app_name, qr_generator=qr_gen)

    auth_service = AuthService(
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        session_repository=session_repo,
        password_hasher=hasher,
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
    booking_service = BookingService(
        unit_of_work_factory=lambda: uow,
        event_repository=event_repo,
        booking_repository=booking_repo,
        clock=clock,
        settings=settings,
    )
    media_service = MediaService(
        unit_of_work_factory=lambda: uow,
        media_repository=media_repo,
        storage=storage,
        image_processor=processor,
        clock=clock,
        settings=settings,
    )
    ticket_service = TicketService(
        booking_repository=booking_repo,
        event_repository=event_repo,
        user_repository=user_repo,
        media_repository=media_repo,
        media_storage=storage,
        ticket_signer=signer,
        pdf_renderer=pdf_renderer,
        clock=clock,
        settings=settings,
    )

    alice_id, bob_id, admin_id = uuid4(), uuid4(), uuid4()
    for uid, name, email, role in [
        (alice_id, "Alice", "alice@example.com", UserRole.USER.value),
        (bob_id, "Bob", "bob@example.com", UserRole.USER.value),
        (admin_id, "Admin", "admin@example.com", UserRole.ADMIN.value),
    ]:
        user_repo.add(
            User(
                id=uid,
                name=name,
                email=email,
                password_hash="stub",
                role=role,
                is_active=True,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
        )

    event = Event(
        id=uuid4(),
        event_code="MEDIA-2027",
        name="Media Summit",
        description=None,
        venue="Hall 1",
        category="conference",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("750.00"),
        total_capacity=50,
        seats_available=20,
        media_id=None,
        created_by=admin_id,
        created_at=clock.now(),
        updated_at=clock.now(),
        deleted_at=None,
    )
    event_repo.add(event)

    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_event_service] = lambda: event_service
    app.dependency_overrides[get_booking_service] = lambda: booking_service
    app.dependency_overrides[get_media_service] = lambda: media_service
    app.dependency_overrides[get_ticket_service] = lambda: ticket_service

    return (
        TestClient(app),
        tokens.create_access_token(user_id=alice_id, role=UserRole.USER.value),
        tokens.create_access_token(user_id=bob_id, role=UserRole.USER.value),
        tokens.create_access_token(user_id=admin_id, role=UserRole.ADMIN.value),
        event,
        signer,
    )


@pytest.mark.api
@pytest.mark.security
def test_media_upload_delivery_and_ticket_pdf_verification_flow(tmp_path: Path) -> None:
    client, alice_token, bob_token, admin_token, event, signer = _setup_media_ticket_client(
        tmp_path
    )
    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    bob_headers = {"Authorization": f"Bearer {bob_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    with client:
        # Customer upload blocked -> 403
        user_upload = client.post(
            "/api/uploads/event-images",
            headers=alice_headers,
            files={"file": ("cover.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        assert user_upload.status_code == 403

        # Disguised HTML rejected -> 415
        bad_upload = client.post(
            "/api/uploads/event-images",
            headers=admin_headers,
            files={"file": ("evil.jpg", b"<html>evil</html>", "image/jpeg")},
        )
        assert bad_upload.status_code == 415

        # Valid admin upload -> 201 and retrievable WebP cover/thumbnail
        uploaded = client.post(
            "/api/uploads/event-images",
            headers=admin_headers,
            files={"file": ("cover.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        assert uploaded.status_code == 201
        media_data = uploaded.json()["data"]
        media_id = media_data["media_id"]
        assert str(tmp_path) not in uploaded.text

        # Unassociated media is restricted to admins until attached to an active event
        assert client.get(f"/api/media/events/{media_id}/cover").status_code == 404
        cover_res = client.get(
            f"/api/media/events/{media_id}/cover",
            headers=admin_headers,
        )
        assert cover_res.status_code == 200
        assert cover_res.headers["content-type"] == "image/webp"
        assert cover_res.headers["x-content-type-options"] == "nosniff"

        # Alice books tickets -> downloads PDF -> Bob/Admin blocked -> Admin verifies QR -> cancel
        booked = client.post(
            f"/api/events/{event.id}/book",
            headers=alice_headers,
            json={"tickets": 2},
        )
        assert booked.status_code == 201
        booking_id = booked.json()["data"]["id"]
        booking_ref = booked.json()["data"]["booking_reference"]

        pdf_res = client.get(f"/api/bookings/{booking_id}/ticket", headers=alice_headers)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert "no-store" in pdf_res.headers["cache-control"]
        reader = PdfReader(BytesIO(pdf_res.content))
        assert booking_ref in (reader.pages[0].extract_text() or "")

        assert (
            client.get(f"/api/bookings/{booking_id}/ticket", headers=bob_headers).status_code == 404
        )
        assert (
            client.get(f"/api/bookings/{booking_id}/ticket", headers=admin_headers).status_code
            == 404
        )

        token = signer.sign(booked.json()["data"]["id"])
        assert (
            client.post(
                "/api/tickets/verify", headers=alice_headers, json={"token": token}
            ).status_code
            == 403
        )
        verified = client.post("/api/tickets/verify", headers=admin_headers, json={"token": token})
        assert verified.status_code == 200
        assert verified.json()["data"]["is_valid"] is True

        client.post(f"/api/bookings/{booking_id}/cancel", headers=alice_headers)
        assert (
            client.get(f"/api/bookings/{booking_id}/ticket", headers=alice_headers).status_code
            == 409
        )

        verified_after = client.post(
            "/api/tickets/verify", headers=admin_headers, json={"token": token}
        )
        assert verified_after.status_code == 200
        assert verified_after.json()["data"]["is_valid"] is False
        assert verified_after.json()["data"]["verification_status"] == "cancelled"


@pytest.mark.api
@pytest.mark.security
def test_welcome_and_idempotent_booking_emails_and_media_replacement_flow(tmp_path: Path) -> None:
    from app.infrastructure.email.fake_sender import FakeEmailSender
    from app.infrastructure.email.template_renderer import JinjaEmailTemplateRenderer
    from app.modules.notifications.service import NotificationService

    client, alice_token, _, admin_token, event, signer = _setup_media_ticket_client(tmp_path)
    alice_headers = {"Authorization": f"Bearer {alice_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    sender = FakeEmailSender()
    client.app.state.notification_service = NotificationService(  # type: ignore[attr-defined]
        settings=build_test_settings(email_enabled=True, email_backend="fake"),
        sender=sender,
        renderer=JinjaEmailTemplateRenderer(),
    )

    with client:
        # Registration welcome email (duplicate fails -> no extra email)
        reg_ok = client.post(
            "/api/auth/register",
            json={
                "name": "Neha",
                "email": "neha.verify@example.com",
                "password": "VerySecurePassword123!",
            },
        )
        assert reg_ok.status_code == 201
        assert (
            client.post(
                "/api/auth/register",
                json={
                    "name": "Neha",
                    "email": "neha.verify@example.com",
                    "password": "VerySecurePassword123!",
                },
            ).status_code
            == 409
        )
        assert len(sender.sent_messages) == 1
        assert "Welcome" in sender.sent_messages[0].subject

        # Failed booking sends no email; idempotent replay sends confirmation only once
        assert (
            client.post(
                f"/api/events/{event.id}/book",
                headers=alice_headers,
                json={"tickets": 999},
            ).status_code
            == 409
        )
        assert len(sender.sent_messages) == 1

        idem_headers = {**alice_headers, "Idempotency-Key": "booking-idem-email-1"}
        first_book = client.post(
            f"/api/events/{event.id}/book",
            headers=idem_headers,
            json={"tickets": 2},
        )
        second_book = client.post(
            f"/api/events/{event.id}/book",
            headers=idem_headers,
            json={"tickets": 2},
        )
        assert first_book.status_code == 201
        assert second_book.status_code == 201
        assert first_book.json()["data"]["id"] == second_book.json()["data"]["id"]
        assert len(sender.sent_messages) == 2  # Exactly one booking confirmation added

        # Image replacement attaches new media and hides replaced media from non-admin access
        up1 = client.post(
            "/api/uploads/event-images",
            headers=admin_headers,
            files={"file": ("first.jpg", _jpeg_bytes(), "image/jpeg")},
        ).json()["data"]["media_id"]
        up2 = client.post(
            "/api/uploads/event-images",
            headers=admin_headers,
            files={"file": ("second.jpg", _jpeg_bytes(), "image/jpeg")},
        ).json()["data"]["media_id"]

        client.put(
            f"/api/events/{event.id}",
            headers=admin_headers,
            json={
                "event_code": event.event_code,
                "name": event.name,
                "description": event.description,
                "venue": event.venue,
                "category": event.category,
                "event_datetime": event.event_datetime.isoformat(),
                "ticket_price": "750.00",
                "media_id": up1,
            },
        )
        assert client.get(f"/api/media/events/{up1}/thumbnail").status_code == 200

        client.put(
            f"/api/events/{event.id}",
            headers=admin_headers,
            json={
                "event_code": event.event_code,
                "name": event.name,
                "description": event.description,
                "venue": event.venue,
                "category": event.category,
                "event_datetime": event.event_datetime.isoformat(),
                "ticket_price": "750.00",
                "media_id": up2,
            },
        )
        assert client.get(f"/api/media/events/{up1}/cover").status_code == 404
        assert client.get(f"/api/media/events/{up2}/cover").status_code == 200

        # Canonical signed QR verification URL works via POST /api/tickets/verify
        booking_id = first_book.json()["data"]["id"]
        token = signer.sign(booking_id)
        verified_url = client.post(
            "/api/tickets/verify",
            headers=admin_headers,
            json={"token": f"http://localhost:5173/admin/verify?token={token}"},
        )
        assert verified_url.status_code == 200
        assert verified_url.json()["data"]["is_valid"] is True
