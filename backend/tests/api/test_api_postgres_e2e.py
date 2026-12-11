"""True end-to-end HTTP API tests exercising FastAPI -> PostgreSQL with zero fakes.

AI-assisted test specification reviewed against Part 6 Section 3.
"""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.factory import create_app
from app.modules.users.models import User
from tests.factories.fakes import build_test_settings
from tests.integration.test_postgres_integration import _LIVE_DB_URL, requires_postgres


def _sample_png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (120, 80), color=(30, 80, 160)).save(buf, format="PNG")
    return buf.getvalue()


@requires_postgres
@pytest.mark.api
@pytest.mark.integration
def test_full_http_lifecycle_against_live_postgresql_without_fakes(tmp_path: Path) -> None:
    assert _LIVE_DB_URL is not None
    settings = build_test_settings(
        database_url=_LIVE_DB_URL,
        media_storage_dir=str(tmp_path / "media"),
        rate_limit_enabled=False,
    )
    engine = create_engine(_LIVE_DB_URL, pool_pre_ping=True)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    hasher = Argon2PasswordHasher()
    tag = uuid4().hex[:8].upper()
    admin_email = f"api-pg-admin-{tag.lower()}@example.com"
    admin_password = "StrongApiAdminPass123!"

    try:
        with session_factory() as s:
            now = datetime.now(UTC)
            with SqlAlchemyUnitOfWork(s):
                s.add(
                    User(
                        id=uuid4(),
                        name="API PG Admin",
                        email=admin_email,
                        password_hash=hasher.hash(admin_password),
                        role=UserRole.ADMIN.value,
                        is_active=True,
                        created_at=now,
                        updated_at=now,
                    )
                )

        # database_health_check=None wires the real PostgreSQL engine & session_factory
        app = create_app(settings=settings)
        with TestClient(app) as client:
            ready = client.get("/api/health/ready")
            assert ready.status_code == 200
            assert ready.json() == {"status": "ready", "checks": {"database": "available"}}

            # Register & sign in two customers + admin via real FastAPI -> PostgreSQL
            cust_a_email = f"api-pg-a-{tag.lower()}@example.com"
            cust_b_email = f"api-pg-b-{tag.lower()}@example.com"
            reg_a = client.post(
                "/api/auth/register",
                json={"name": "Customer A", "email": cust_a_email, "password": "PasswordOne123!"},
            )
            assert reg_a.status_code == 201
            reg_b = client.post(
                "/api/auth/register",
                json={"name": "Customer B", "email": cust_b_email, "password": "PasswordTwo123!"},
            )
            assert reg_b.status_code == 201

            admin_token = client.post(
                "/api/auth/login",
                json={"email": admin_email, "password": admin_password},
            ).json()["data"]["access_token"]
            cust_a_token = client.post(
                "/api/auth/login",
                json={"email": cust_a_email, "password": "PasswordOne123!"},
            ).json()["data"]["access_token"]
            cust_b_token = client.post(
                "/api/auth/login",
                json={"email": cust_b_email, "password": "PasswordTwo123!"},
            ).json()["data"]["access_token"]

            admin_headers = {"Authorization": f"Bearer {admin_token}"}
            cust_a_headers = {"Authorization": f"Bearer {cust_a_token}"}
            cust_b_headers = {"Authorization": f"Bearer {cust_b_token}"}

            # Admin uploads cover image and creates event persisted in PostgreSQL
            upload_res = client.post(
                "/api/uploads/event-images",
                headers=admin_headers,
                files={"file": ("cover.png", _sample_png_bytes(), "image/png")},
            )
            assert upload_res.status_code == 201
            media_id = upload_res.json()["data"]["media_id"]

            # Unattached media is hidden from public (404) until linked, readable by Admin
            assert client.get(f"/api/media/events/{media_id}/cover").status_code == 404
            admin_preview = client.get(f"/api/media/events/{media_id}/cover", headers=admin_headers)
            assert admin_preview.status_code == 200
            assert "private, no-store" in admin_preview.headers["cache-control"]

            future_dt = (datetime.now(UTC) + timedelta(days=7)).isoformat()
            create_event_res = client.post(
                "/api/events",
                headers=admin_headers,
                json={
                    "event_code": f"E2EPG-{tag}",
                    "name": f"Postgres Live Gala {tag}",
                    "description": "True HTTP to Postgres E2E",
                    "venue": f"Auditorium {tag}",
                    "category": "concert",
                    "event_datetime": future_dt,
                    "ticket_price": "1200.00",
                    "seats_available": 10,
                    "media_id": media_id,
                },
            )
            assert create_event_res.status_code == 201
            event_id = create_event_res.json()["data"]["id"]

            cover_res = client.get(f"/api/media/events/{media_id}/cover")
            assert cover_res.status_code == 200
            assert cover_res.headers["content-type"].startswith("image/")

            # Search & customer privilege boundary
            search_res = client.get(
                f"/api/events/search?name={tag}&min_price=1000&max_price=1500",
                headers=cust_a_headers,
            )
            assert search_res.status_code == 200
            assert len(search_res.json()["data"]) == 1

            assert (
                client.put(
                    f"/api/events/{event_id}",
                    headers=cust_a_headers,
                    json={
                        "event_code": f"E2EPG-{tag}",
                        "name": "Hijacked",
                        "venue": "Auditorium",
                        "category": "concert",
                        "event_datetime": future_dt,
                        "ticket_price": "1.00",
                    },
                ).status_code
                == 403
            )

            # Booking with Idempotency-Key + conflict detection
            idem_key = f"pg-e2e-{tag}"
            book_res = client.post(
                f"/api/events/{event_id}/book",
                headers={**cust_a_headers, "Idempotency-Key": idem_key},
                json={"tickets": 2},
            )
            assert book_res.status_code == 201
            booking_id = book_res.json()["data"]["id"]
            assert book_res.json()["data"]["total_price"] == "2400.00"

            replay_res = client.post(
                f"/api/events/{event_id}/book",
                headers={**cust_a_headers, "Idempotency-Key": idem_key},
                json={"tickets": 2},
            )
            assert replay_res.status_code == 201
            assert replay_res.json()["data"]["id"] == booking_id

            conflict_res = client.post(
                f"/api/events/{event_id}/book",
                headers={**cust_a_headers, "Idempotency-Key": idem_key},
                json={"tickets": 3},
            )
            assert conflict_res.status_code == 409
            assert conflict_res.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

            # Owner downloads real PDF ticket; Customer B blocked with 404 (IDOR protection)
            pdf_res = client.get(f"/api/bookings/{booking_id}/ticket", headers=cust_a_headers)
            assert pdf_res.status_code == 200
            assert pdf_res.headers["content-type"] == "application/pdf"
            assert pdf_res.content.startswith(b"%PDF-")

            assert (
                client.get(f"/api/bookings/{booking_id}/ticket", headers=cust_b_headers).status_code
                == 404
            )
            cancel_idor = client.post(
                f"/api/bookings/{booking_id}/cancel",
                headers=cust_b_headers,
            )
            assert cancel_idor.status_code == 404

            # Price update + seat addition preserve historical booking price (2400.00)
            assert (
                client.post(
                    f"/api/events/{event_id}/add-seats",
                    headers=admin_headers,
                    json={"seats": 5},
                ).json()["data"]["seats_available"]
                == 13
            )
            assert (
                client.put(
                    f"/api/events/{event_id}",
                    headers=admin_headers,
                    json={
                        "event_code": f"E2EPG-{tag}",
                        "name": f"Postgres Live Gala {tag}",
                        "description": "True HTTP to Postgres E2E",
                        "venue": f"Auditorium {tag}",
                        "category": "concert",
                        "event_datetime": future_dt,
                        "ticket_price": "1800.00",
                        "media_id": media_id,
                    },
                ).status_code
                == 200
            )
            me_res = client.get("/api/bookings/me", headers=cust_a_headers)
            assert me_res.status_code == 200
            assert me_res.json()["data"][0]["total_price"] == "2400.00"

            # Cancel booking -> restores 2 seats (13 -> 15); duplicate & PDF denied (409)
            cancel_res = client.post(
                f"/api/bookings/{booking_id}/cancel",
                headers=cust_a_headers,
            )
            assert cancel_res.status_code == 200
            assert cancel_res.json()["data"]["tickets_restored"] == 2
            dup_cancel = client.post(
                f"/api/bookings/{booking_id}/cancel",
                headers=cust_a_headers,
            )
            assert dup_cancel.status_code == 409
            assert (
                client.get(f"/api/bookings/{booking_id}/ticket", headers=cust_a_headers).status_code
                == 409
            )

            event_after_cancel = client.get(f"/api/events/{event_id}", headers=cust_a_headers)
            assert event_after_cancel.json()["data"]["seats_available"] == 15
            assert event_after_cancel.json()["data"]["total_capacity"] == 15

            # Delete event now permitted with 0 confirmed bookings
            del_res = client.delete(f"/api/events/{event_id}", headers=admin_headers)
            assert del_res.status_code == 204
            assert client.get(f"/api/events/{event_id}", headers=cust_a_headers).status_code == 404
    finally:
        engine.dispose()
