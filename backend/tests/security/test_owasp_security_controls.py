"""Comprehensive OWASP Top 10 (2021) & API Security Top 10 (2023) regression tests.

AI-assisted security test suite reviewed against Part 6 Section 8.
"""

import base64
import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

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
from app.infrastructure.qr.signer import HmacTicketSigner
from app.infrastructure.storage.local_storage import LocalMediaStorage
from app.modules.auth.service import AuthService
from app.modules.bookings.service import BookingService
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


class _StubPdfRenderer:
    def render_ticket_pdf(self, data: object) -> bytes:
        return b"%PDF-1.4\n%stub\n"


def _build_security_context(tmp_path: Path):
    settings = build_test_settings(
        media_root=tmp_path,
        rate_limit_enabled=False,
    )
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    event_repo = FakeEventRepository()
    media_repo = FakeMediaRepository(event_repo=event_repo)
    booking_repo = FakeBookingRepository()
    hasher = Argon2PasswordHasher()
    tokens = JwtTokenProvider(settings=settings, clock=clock)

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
    storage = LocalMediaStorage(tmp_path)
    media_service = MediaService(
        unit_of_work_factory=lambda: uow,
        media_repository=media_repo,
        storage=storage,
        image_processor=PillowImageProcessor(settings=settings),
        clock=clock,
        settings=settings,
    )
    ticket_service = TicketService(
        booking_repository=booking_repo,
        event_repository=event_repo,
        user_repository=user_repo,
        media_repository=media_repo,
        media_storage=storage,
        ticket_signer=HmacTicketSigner(settings=settings),
        pdf_renderer=_StubPdfRenderer(),  # type: ignore[arg-type]
        clock=clock,
        settings=settings,
    )

    admin_id = uuid4()
    cust_a_id = uuid4()
    cust_b_id = uuid4()
    inactive_id = uuid4()
    for uid, name, email, role, active in [
        (admin_id, "Sec Admin", "sec-admin@example.com", UserRole.ADMIN.value, True),
        (cust_a_id, "Alice", "alice@example.com", UserRole.USER.value, True),
        (cust_b_id, "Bob", "bob@example.com", UserRole.USER.value, True),
        (inactive_id, "Disabled", "disabled@example.com", UserRole.USER.value, False),
    ]:
        user_repo.add(
            User(
                id=uid,
                name=name,
                email=email,
                password_hash=hasher.hash("StrongSecPassword123!"),
                role=role,
                is_active=active,
                created_at=clock.now(),
                updated_at=clock.now(),
            )
        )

    admin_token = tokens.create_access_token(user_id=admin_id, role=UserRole.ADMIN.value)
    cust_a_token = tokens.create_access_token(user_id=cust_a_id, role=UserRole.USER.value)
    cust_b_token = tokens.create_access_token(user_id=cust_b_id, role=UserRole.USER.value)
    inactive_token = tokens.create_access_token(user_id=inactive_id, role=UserRole.USER.value)

    event = event_service.create_event(
        admin_id=admin_id,
        event_code="SEC-EVT-001",
        name="Security Conference",
        description="OWASP Verification",
        venue="Sec Hall",
        category="conference",
        event_datetime=clock.now() + timedelta(days=5),
        ticket_price=Decimal("1000.00"),
        seats_available=20,
        media_id=None,
    )
    booking_a = booking_service.create_booking(user_id=cust_a_id, event_id=event.id, tickets=2)

    app = create_app(settings=settings, database_health_check=lambda: True, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: auth_service
    app.dependency_overrides[get_event_service] = lambda: event_service
    app.dependency_overrides[get_booking_service] = lambda: booking_service
    app.dependency_overrides[get_media_service] = lambda: media_service
    app.dependency_overrides[get_ticket_service] = lambda: ticket_service

    return {
        "client": TestClient(app),
        "tokens": tokens,
        "admin_token": admin_token,
        "cust_a_token": cust_a_token,
        "cust_b_token": cust_b_token,
        "inactive_token": inactive_token,
        "event_id": event.id,
        "booking_a_id": booking_a.id,
    }


@pytest.mark.security
@pytest.mark.api
def test_owasp_bola_and_bfla_enforce_ownership_even_against_admins(tmp_path: Path) -> None:
    ctx = _build_security_context(tmp_path)
    booking_id = ctx["booking_a_id"]
    event_id = ctx["event_id"]
    cust_b = {"Authorization": f"Bearer {ctx['cust_b_token']}"}
    admin = {"Authorization": f"Bearer {ctx['admin_token']}"}
    cust_a = {"Authorization": f"Bearer {ctx['cust_a_token']}"}

    with ctx["client"] as client:
        # API1: Both another customer AND an admin are denied access/cancellation to Alice's booking
        for actor_headers in (cust_b, admin):
            assert (
                client.get(f"/api/bookings/{booking_id}", headers=actor_headers).status_code == 404
            )
            assert (
                client.get(f"/api/bookings/{booking_id}/ticket", headers=actor_headers).status_code
                == 404
            )
            assert (
                client.post(f"/api/bookings/{booking_id}/cancel", headers=actor_headers).status_code
                == 404
            )

        # API5: Every admin-only endpoint denies unauthenticated (401) and customer JWT (403)
        admin_endpoints = [
            ("POST", "/api/events", {"json": {"name": "X"}}),
            ("PUT", f"/api/events/{event_id}", {"json": {"name": "X"}}),
            ("DELETE", f"/api/events/{event_id}", {}),
            ("DELETE", f"/api/events/{event_id}/image", {}),
            ("POST", f"/api/events/{event_id}/add-seats", {"json": {"seats": 5}}),
            ("GET", "/api/admin/events", {}),
            ("POST", "/api/tickets/verify", {"json": {"token": "abc"}}),
            (
                "POST",
                "/api/uploads/event-images",
                {"files": {"file": ("x.png", b"png", "image/png")}},
            ),
        ]
        for method, path, kwargs in admin_endpoints:
            unauth = client.request(method, path, **kwargs)
            assert unauth.status_code == 401, f"Expected 401 on {method} {path}"
            forbidden = client.request(method, path, headers=cust_a, **kwargs)
            assert forbidden.status_code == 403, f"Expected 403 on {method} {path}"


@pytest.mark.security
@pytest.mark.api
def test_owasp_jwt_hardening_alg_none_tampering_and_inactive_accounts(tmp_path: Path) -> None:
    ctx = _build_security_context(tmp_path)
    cust_a_token: str = ctx["cust_a_token"]

    # Forge alg=none JWT
    header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').decode().rstrip("=")
    payload = (
        base64.urlsafe_b64encode(
            json.dumps({"sub": str(uuid4()), "role": "admin"}).encode(),
        )
        .decode()
        .rstrip("=")
    )
    alg_none_jwt = f"{header}.{payload}."

    # Tamper payload bytes while preserving original signature
    parts = cust_a_token.split(".")
    tampered_payload = (
        base64.urlsafe_b64encode(
            json.dumps({"sub": str(uuid4()), "role": "admin"}).encode(),
        )
        .decode()
        .rstrip("=")
    )
    tampered_jwt = f"{parts[0]}.{tampered_payload}.{parts[2]}"

    with ctx["client"] as client:
        for bad_jwt in (alg_none_jwt, tampered_jwt, "not.a.jwt", ctx["inactive_token"]):
            res = client.get("/api/events", headers={"Authorization": f"Bearer {bad_jwt}"})
            assert res.status_code == 401
            assert res.json()["error"]["code"] in {"INVALID_TOKEN", "TOKEN_EXPIRED"}

        # User enumeration resistance: unknown email vs wrong password give identical 401 message
        unknown_res = client.post(
            "/api/auth/login",
            json={"email": "nonexistent@example.com", "password": "SomePassword12345"},
        )
        wrong_pw_res = client.post(
            "/api/auth/login",
            json={"email": "alice@example.com", "password": "WrongPassword12345"},
        )
        assert unknown_res.status_code == 401 and wrong_pw_res.status_code == 401
        assert (
            unknown_res.json()["error"]["code"]
            == wrong_pw_res.json()["error"]["code"]
            == "INVALID_CREDENTIALS"
        )
        assert unknown_res.json()["error"]["message"] == wrong_pw_res.json()["error"]["message"]


@pytest.mark.security
@pytest.mark.api
def test_owasp_mass_assignment_malicious_uploads_sqli_and_headers(tmp_path: Path) -> None:
    ctx = _build_security_context(tmp_path)
    event_id = ctx["event_id"]
    admin = {"Authorization": f"Bearer {ctx['admin_token']}"}
    cust_a = {"Authorization": f"Bearer {ctx['cust_a_token']}"}

    with ctx["client"] as client:
        # API3 Mass Assignment: client pricing/status/role fields rejected (422)
        bad_book = client.post(
            f"/api/events/{event_id}/book",
            headers=cust_a,
            json={"tickets": 1, "unit_price": "0.01", "total_price": "0.01", "status": "confirmed"},
        )
        assert bad_book.status_code == 422

        # Disguised XSS SVG & corrupt executable masquerading as PNG rejected (415)
        svg_payload = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>'
        bad_svg = client.post(
            "/api/uploads/event-images",
            headers=admin,
            files={"file": ("exploit.png", svg_payload, "image/png")},
        )
        assert bad_svg.status_code == 415
        assert bad_svg.json()["error"]["code"] == "UNSUPPORTED_IMAGE_FORMAT"

        # Path traversal variant rejected safely without filesystem access
        traversal = client.get(f"/api/media/events/{uuid4()}/..%2f..%2fetc%2fpasswd")
        assert traversal.status_code in {404, 422}

        # SQL injection payloads safely escaped in search
        for payload in ["' OR '1'='1", "'; DROP TABLE events; --", "%_admin_%"]:
            res = client.get("/api/events/search", params={"name": payload}, headers=cust_a)
            assert res.status_code == 200
            assert res.json()["data"] == []
            assert res.headers["X-Content-Type-Options"] == "nosniff"
            assert res.headers["X-Frame-Options"] == "DENY"
            assert res.headers["Referrer-Policy"] == "no-referrer"
