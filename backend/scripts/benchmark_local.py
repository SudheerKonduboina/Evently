"""Reproducible local performance, query-plan, contention, and pool check script.

Runs strictly against PostgreSQL ``event_booking_test`` and outputs measured metrics
for Section 9 documentation without fabrications or unsafe production overrides.
"""

from __future__ import annotations

import argparse
import gc
import io
import json
import os
import secrets
import statistics
import sys
import threading
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import httpx
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.core.constants import BookingStatus, EventCategory, UserRole
from app.core.request_context import UtcClock
from app.core.security.password_hasher import Argon2PasswordHasher
from app.infrastructure.qr.signer import HmacTicketSigner

BENCH_PASSWORD = f"{secrets.token_urlsafe(18)}!Aa1"
SAMPLE_CATEGORIES = [
    EventCategory.TECHNOLOGY.value,
    EventCategory.CONCERT.value,
    EventCategory.CONFERENCE.value,
    EventCategory.WORKSHOP.value,
    EventCategory.SPORTS.value,
    EventCategory.FESTIVAL.value,
]


@dataclass(slots=True)
class LatencySummary:
    """Measured latency statistics in milliseconds for an HTTP operation."""

    operation: str
    requests: int
    errors: int
    min_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    mean_ms: float
    rps: float


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (len(sorted_values) - 1) * (pct / 100.0)
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    fraction = rank - low
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * fraction


def _summarize(
    operation: str,
    latencies_ms: list[float],
    total_wall_seconds: float,
    errors: int,
) -> LatencySummary:
    ordered = sorted(latencies_ms)
    count = len(ordered)
    return LatencySummary(
        operation=operation,
        requests=count,
        errors=errors,
        min_ms=round(ordered[0], 2) if ordered else 0.0,
        p50_ms=round(_percentile(ordered, 50.0), 2),
        p95_ms=round(_percentile(ordered, 95.0), 2),
        p99_ms=round(_percentile(ordered, 99.0), 2),
        max_ms=round(ordered[-1], 2) if ordered else 0.0,
        mean_ms=round(statistics.fmean(ordered), 2) if ordered else 0.0,
        rps=round(count / total_wall_seconds, 2) if total_wall_seconds > 0 else 0.0,
    )


def _assert_test_database(engine: Engine) -> None:
    with engine.connect() as conn:
        db_name = str(conn.execute(text("SELECT current_database()")).scalar_one())
    if db_name != "event_booking_test":
        raise RuntimeError(
            f"Safety guard aborted benchmark: current_database()={db_name!r}, "
            "expected 'event_booking_test'."
        )


def _make_sample_png_bytes() -> bytes:
    image = Image.new("RGB", (640, 360), color=(29, 78, 216))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _reset_and_seed_dataset(engine: Engine) -> dict[str, Any]:
    """Reset event_booking_test rows and seed 100 users, 100 events, 500 bookings."""
    _assert_test_database(engine)
    hasher = Argon2PasswordHasher()
    shared_hash = hasher.hash(BENCH_PASSWORD)
    now = datetime.now(UTC)

    admin_id = uuid4()
    admin_email = "bench.admin@example.com"
    customer_ids = [uuid4() for _ in range(100)]
    customer_emails = [f"bench.user.{idx:03d}@example.com" for idx in range(100)]
    event_ids = [uuid4() for _ in range(100)]

    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE booking_idempotency_keys, bookings, events, "
                "media_assets, refresh_sessions, users CASCADE"
            )
        )

        users_rows = [
            {
                "id": admin_id,
                "name": "Benchmark Admin",
                "email": admin_email,
                "password_hash": shared_hash,
                "role": UserRole.ADMIN.value,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
        ]
        for idx, uid in enumerate(customer_ids):
            users_rows.append(
                {
                    "id": uid,
                    "name": f"Benchmark Customer {idx:03d}",
                    "email": customer_emails[idx],
                    "password_hash": shared_hash,
                    "role": UserRole.USER.value,
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
            )
        conn.execute(
            text(
                "INSERT INTO users "
                "(id, name, email, password_hash, role, is_active, created_at, updated_at) "
                "VALUES (:id, :name, :email, :password_hash, :role, :is_active, "
                ":created_at, :updated_at)"
            ),
            users_rows,
        )

        # Precompute 500 bookings (5 per event * 100 events) preserving seat consistency.
        events_rows: list[dict[str, Any]] = []
        bookings_rows: list[dict[str, Any]] = []
        booking_counter = 1
        for e_idx, eid in enumerate(event_ids):
            total_cap = 200
            price = Decimal("499.00") + Decimal(e_idx * 25)
            confirmed_seats = 0
            for slot in range(5):
                qty = 2 if slot < 4 else 1
                is_cancelled = slot == 4 and (e_idx % 3 == 0)
                status = (
                    BookingStatus.CANCELLED.value if is_cancelled else BookingStatus.CONFIRMED.value
                )
                if not is_cancelled:
                    confirmed_seats += qty
                user_id = customer_ids[(e_idx * 5 + slot) % len(customer_ids)]
                booked_at = now - timedelta(hours=(500 - booking_counter))
                bookings_rows.append(
                    {
                        "id": uuid4(),
                        "booking_reference": f"BKG-BENCH{booking_counter:05d}",
                        "user_id": user_id,
                        "event_id": eid,
                        "tickets": qty,
                        "unit_price": price,
                        "total_price": price * qty,
                        "currency": "INR",
                        "status": status,
                        "booked_at": booked_at,
                        "cancelled_at": booked_at + timedelta(minutes=10) if is_cancelled else None,
                        "created_at": booked_at,
                        "updated_at": booked_at,
                    }
                )
                booking_counter += 1

            cat = SAMPLE_CATEGORIES[e_idx % len(SAMPLE_CATEGORIES)]
            city = ["Bengaluru", "Mumbai", "Hyderabad", "Pune"][e_idx % 4]
            events_rows.append(
                {
                    "id": eid,
                    "event_code": f"BENCH-EVT-{e_idx:04d}",
                    "name": f"Evently Summit {e_idx:03d} ({cat.title()})",
                    "description": "Synthetic scale benchmark event for PostgreSQL validation.",
                    "venue": f"{city} Convention Hall {e_idx % 10}",
                    "category": cat,
                    "event_datetime": now + timedelta(days=5 + (e_idx % 60), hours=e_idx % 12),
                    "ticket_price": price,
                    "total_capacity": total_cap,
                    "seats_available": total_cap - confirmed_seats,
                    "media_id": None,
                    "created_by": admin_id,
                    "created_at": now,
                    "updated_at": now,
                    "deleted_at": None,
                }
            )

        conn.execute(
            text(
                "INSERT INTO events "
                "(id, event_code, name, description, venue, category, event_datetime, "
                "ticket_price, total_capacity, seats_available, media_id, created_by, "
                "created_at, updated_at, deleted_at) "
                "VALUES (:id, :event_code, :name, :description, :venue, :category, "
                ":event_datetime, :ticket_price, :total_capacity, :seats_available, "
                ":media_id, :created_by, :created_at, :updated_at, :deleted_at)"
            ),
            events_rows,
        )
        conn.execute(
            text(
                "INSERT INTO bookings "
                "(id, booking_reference, user_id, event_id, tickets, unit_price, "
                "total_price, currency, status, booked_at, cancelled_at, created_at, updated_at) "
                "VALUES (:id, :booking_reference, :user_id, :event_id, :tickets, :unit_price, "
                ":total_price, :currency, :status, :booked_at, :cancelled_at, "
                ":created_at, :updated_at)"
            ),
            bookings_rows,
        )

    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("ANALYZE users;"))
        conn.execute(text("ANALYZE events;"))
        conn.execute(text("ANALYZE bookings;"))

    return {
        "admin_email": admin_email,
        "primary_customer_id": str(customer_ids[0]),
        "primary_customer_email": customer_emails[0],
        "secondary_customer_email": customer_emails[1],
        "sample_event_id": str(event_ids[0]),
        "event_ids": [str(eid) for eid in event_ids[:25]],
    }


def _collect_explain_plans(engine: Engine, seed_info: dict[str, Any]) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    queries: list[tuple[str, str, dict[str, Any]]] = [
        (
            "upcoming_events_page_1",
            "SELECT id, event_code, name, event_datetime, ticket_price, seats_available "
            "FROM events WHERE deleted_at IS NULL AND event_datetime > :now "
            "ORDER BY event_datetime ASC, id ASC LIMIT 12 OFFSET 0",
            {"now": now},
        ),
        (
            "filtered_search_category_price_date",
            "SELECT id, event_code, name, event_datetime, ticket_price "
            "FROM events WHERE deleted_at IS NULL AND event_datetime > :now "
            "AND category = :cat AND ticket_price >= :pmin AND ticket_price <= :pmax "
            "ORDER BY event_datetime ASC, id ASC LIMIT 12 OFFSET 0",
            {
                "now": now,
                "cat": EventCategory.TECHNOLOGY.value,
                "pmin": Decimal("400.00"),
                "pmax": Decimal("2000.00"),
            },
        ),
        (
            "text_ilike_name_search",
            "SELECT id, event_code, name, venue "
            "FROM events WHERE deleted_at IS NULL AND event_datetime > :now "
            "AND name ILIKE :pat ESCAPE '\\' "
            "ORDER BY event_datetime ASC, id ASC LIMIT 12 OFFSET 0",
            {"now": now, "pat": "%Summit 01%"},
        ),
        (
            "my_bookings_history",
            "SELECT id, booking_reference, event_id, tickets, total_price, status "
            "FROM bookings WHERE user_id = :uid "
            "ORDER BY booked_at DESC, id DESC LIMIT 12 OFFSET 0",
            {"uid": UUID(seed_info["primary_customer_id"])},
        ),
        (
            "user_login_email_lookup",
            "SELECT id, email, role, is_active FROM users WHERE email = :email",
            {"email": seed_info["primary_customer_email"]},
        ),
        (
            "booking_event_for_update_lock",
            "SELECT id, seats_available, ticket_price FROM events "
            "WHERE id = :eid AND deleted_at IS NULL FOR UPDATE",
            {"eid": UUID(seed_info["sample_event_id"])},
        ),
    ]

    plans: list[dict[str, Any]] = []
    with engine.begin() as conn:
        for name, sql, params in queries:
            rows = conn.execute(text(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}"), params)
            plan_json = rows.scalar_one()
            top = plan_json[0]
            plans.append(
                {
                    "query": name,
                    "planning_time_ms": round(float(top.get("Planning Time", 0.0)), 3),
                    "execution_time_ms": round(float(top.get("Execution Time", 0.0)), 3),
                    "node_type": top["Plan"].get("Node Type"),
                    "relation": top["Plan"].get("Relation Name"),
                    "shared_hit_blocks": top["Plan"].get("Shared Hit Blocks", 0),
                    "shared_read_blocks": top["Plan"].get("Shared Read Blocks", 0),
                }
            )
    return plans


def _measure_operation(
    name: str,
    count: int,
    fn: Any,
    *,
    warmup: int = 2,
) -> LatencySummary:
    for i in range(warmup):
        fn(-1 - i)
    latencies: list[float] = []
    errors = 0
    wall_start = time.perf_counter()
    for i in range(count):
        req_start = time.perf_counter()
        ok = fn(i)
        elapsed_ms = (time.perf_counter() - req_start) * 1000.0
        latencies.append(elapsed_ms)
        if not ok:
            errors += 1
    wall_total = time.perf_counter() - wall_start
    return _summarize(name, latencies, wall_total, errors)


def _run_http_benchmarks(
    base_url: str, settings: Settings, seed_info: dict[str, Any]
) -> dict[str, Any]:
    client = httpx.Client(base_url=base_url, timeout=15.0)
    try:
        # Authenticate primary customer & admin
        cust_login = client.post(
            "/api/auth/login",
            json={"email": seed_info["primary_customer_email"], "password": BENCH_PASSWORD},
        )
        cust_login.raise_for_status()
        cust_token = cust_login.json()["data"]["access_token"]
        cust_headers = {"Authorization": f"Bearer {cust_token}"}

        admin_login = client.post(
            "/api/auth/login",
            json={"email": seed_info["admin_email"], "password": BENCH_PASSWORD},
        )
        admin_login.raise_for_status()
        admin_token = admin_login.json()["data"]["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        sample_event_id = seed_info["sample_event_id"]
        png_bytes = _make_sample_png_bytes()
        signer = HmacTicketSigner(settings=settings)

        created_booking_ids: list[str] = []

        def bench_book(idx: int) -> bool:
            eid = seed_info["event_ids"][abs(idx) % 10]
            r = client.post(
                f"/api/events/{eid}/book",
                json={"tickets": 1},
                headers=cust_headers,
            )
            if r.status_code == 201:
                if idx >= 0:
                    created_booking_ids.append(r.json()["data"]["id"])
                return True
            return False

        reg_counter = 0

        def bench_register(idx: int) -> bool:
            nonlocal reg_counter
            reg_counter += 1
            email = f"bench.reg.{reg_counter}.{uuid4().hex[:6]}@example.com"
            r = client.post(
                "/api/auth/register",
                json={"name": "Bench Reg User", "email": email, "password": BENCH_PASSWORD},
            )
            return r.status_code == 201

        def bench_cancel(idx: int) -> bool:
            if idx < 0:
                r = client.post(
                    f"/api/events/{sample_event_id}/book",
                    json={"tickets": 1},
                    headers=cust_headers,
                )
                bid = r.json()["data"]["id"]
            else:
                # Cancel a booking not yet used for PDF/verify
                r = client.post(
                    f"/api/events/{sample_event_id}/book",
                    json={"tickets": 1},
                    headers=cust_headers,
                )
                bid = r.json()["data"]["id"]
            cancel_resp = client.post(f"/api/bookings/{bid}/cancel", headers=cust_headers)
            return cancel_resp.status_code == 200

        summaries: list[LatencySummary] = []
        summaries.append(
            _measure_operation(
                "GET /api/health/live",
                20,
                lambda _: client.get("/api/health/live").status_code == 200,
            )
        )
        summaries.append(
            _measure_operation(
                "GET /api/health/ready",
                20,
                lambda _: client.get("/api/health/ready").status_code == 200,
            )
        )
        summaries.append(_measure_operation("POST /api/auth/register", 5, bench_register, warmup=1))
        summaries.append(
            _measure_operation(
                "POST /api/auth/login",
                10,
                lambda _: (
                    client.post(
                        "/api/auth/login",
                        json={
                            "email": seed_info["secondary_customer_email"],
                            "password": BENCH_PASSWORD,
                        },
                    ).status_code
                    == 200
                ),
                warmup=1,
            )
        )
        summaries.append(
            _measure_operation(
                "GET /api/events",
                25,
                lambda _: (
                    client.get("/api/events?page=1&page_size=12", headers=cust_headers).status_code
                    == 200
                ),
            )
        )
        summaries.append(
            _measure_operation(
                "GET /api/events/search (filtered)",
                25,
                lambda _: (
                    client.get(
                        "/api/events/search?name=Summit&category=technology&min_price=400&max_price=2500&page=1&page_size=12",
                        headers=cust_headers,
                    ).status_code
                    == 200
                ),
            )
        )
        summaries.append(
            _measure_operation(
                "GET /api/events/{id}",
                25,
                lambda _: (
                    client.get(f"/api/events/{sample_event_id}", headers=cust_headers).status_code
                    == 200
                ),
            )
        )
        summaries.append(_measure_operation("POST /api/events/{id}/book", 15, bench_book))
        summaries.append(
            _measure_operation(
                "GET /api/bookings/me",
                20,
                lambda _: (
                    client.get(
                        "/api/bookings/me?page=1&page_size=12", headers=cust_headers
                    ).status_code
                    == 200
                ),
            )
        )

        # PDF + QR Verification on real confirmed booking
        confirmed_bid = created_booking_ids[0]
        summaries.append(
            _measure_operation(
                "GET /api/bookings/{id}/ticket (PDF+QR)",
                15,
                lambda _: (
                    client.get(
                        f"/api/bookings/{confirmed_bid}/ticket", headers=cust_headers
                    ).status_code
                    == 200
                ),
            )
        )
        qr_token = signer.sign(UUID(confirmed_bid))
        summaries.append(
            _measure_operation(
                "POST /api/tickets/verify",
                15,
                lambda _: (
                    client.post(
                        "/api/tickets/verify", json={"token": qr_token}, headers=admin_headers
                    ).status_code
                    == 200
                ),
            )
        )
        summaries.append(
            _measure_operation("POST /api/bookings/{id}/cancel", 10, bench_cancel, warmup=1)
        )

        evt_seq = 0

        def bench_create_event(idx: int) -> bool:
            nonlocal evt_seq
            evt_seq += 1
            r = client.post(
                "/api/events",
                json={
                    "event_code": f"BENCH-NEW-{evt_seq:04d}-{uuid4().hex[:4]}",
                    "name": f"Benchmark Created Event {evt_seq}",
                    "description": "Created during API throughput benchmark.",
                    "venue": "Bengaluru Arena",
                    "category": EventCategory.CONFERENCE.value,
                    "event_datetime": (datetime.now(UTC) + timedelta(days=20)).isoformat(),
                    "ticket_price": "999.00",
                    "seats_available": 100,
                },
                headers=admin_headers,
            )
            return r.status_code == 201

        summaries.append(
            _measure_operation("POST /api/events (Admin)", 10, bench_create_event, warmup=1)
        )
        summaries.append(
            _measure_operation(
                "POST /api/uploads/event-images (Admin)",
                8,
                lambda _: (
                    client.post(
                        "/api/uploads/event-images",
                        files={"file": ("cover.png", png_bytes, "image/png")},
                        headers=admin_headers,
                    ).status_code
                    == 201
                ),
                warmup=1,
            )
        )

        # Mixed 15-worker concurrent load test across discovery, search, booking, ticket, history.
        mixed_latencies: list[float] = []
        mixed_lock = threading.Lock()
        mixed_ok = 0
        mixed_conflict = 0
        mixed_unexpected = 0

        def mixed_worker(worker_idx: int) -> None:
            nonlocal mixed_ok, mixed_conflict, mixed_unexpected
            with httpx.Client(base_url=base_url, timeout=15.0) as wclient:
                for step in range(6):
                    t0 = time.perf_counter()
                    if step in {0, 3}:
                        resp = wclient.get("/api/events?page=1&page_size=12", headers=cust_headers)
                        expected = {200}
                    elif step == 1:
                        resp = wclient.get(
                            "/api/events/search?category=concert&page=1&page_size=12",
                            headers=cust_headers,
                        )
                        expected = {200}
                    elif step == 2:
                        eid = seed_info["event_ids"][(worker_idx + step) % 10]
                        resp = wclient.post(
                            f"/api/events/{eid}/book",
                            json={"tickets": 1},
                            headers=cust_headers,
                        )
                        expected = {201, 409}
                    elif step == 4:
                        resp = wclient.get(
                            "/api/bookings/me?page=1&page_size=12", headers=cust_headers
                        )
                        expected = {200}
                    else:
                        resp = wclient.get(
                            f"/api/bookings/{confirmed_bid}/ticket", headers=cust_headers
                        )
                        expected = {200}
                    ms = (time.perf_counter() - t0) * 1000.0
                    with mixed_lock:
                        mixed_latencies.append(ms)
                        if resp.status_code in {200, 201}:
                            mixed_ok += 1
                        elif resp.status_code in expected:
                            mixed_conflict += 1
                        else:
                            mixed_unexpected += 1

        mix_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=15) as pool:
            list(pool.map(mixed_worker, range(15)))
        mix_wall = time.perf_counter() - mix_start
        mix_summary = _summarize(
            "Mixed 15-Worker Load (90 reqs)", mixed_latencies, mix_wall, mixed_unexpected
        )

        # Hot-event 20-thread seat contention storm (10 seats, 20 simultaneous requests).
        hot_resp = client.post(
            "/api/events",
            json={
                "event_code": f"BENCH-HOT-{uuid4().hex[:6]}",
                "name": "Hot Contention Event",
                "description": "Contention test event with 10 seats.",
                "venue": "Hyderabad Stadium",
                "category": EventCategory.CONCERT.value,
                "event_datetime": (datetime.now(UTC) + timedelta(days=15)).isoformat(),
                "ticket_price": "750.00",
                "seats_available": 10,
            },
            headers=admin_headers,
        )
        hot_resp.raise_for_status()
        hot_event_id = hot_resp.json()["data"]["id"]

        barrier = threading.Barrier(20)
        hot_results: list[tuple[int, str | None, float]] = []
        hot_lock = threading.Lock()

        def storm_worker(i: int) -> None:
            with httpx.Client(base_url=base_url, timeout=15.0) as sclient:
                barrier.wait(timeout=10.0)
                t0 = time.perf_counter()
                r = sclient.post(
                    f"/api/events/{hot_event_id}/book",
                    json={"tickets": 1},
                    headers=cust_headers,
                )
                ms = (time.perf_counter() - t0) * 1000.0
                code = None
                if r.status_code != 201:
                    code = r.json().get("error", {}).get("code")
                with hot_lock:
                    hot_results.append((r.status_code, code, ms))

        storm_start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=20) as pool:
            list(pool.map(storm_worker, range(20)))
        storm_wall = time.perf_counter() - storm_start

        hot_detail = client.get(f"/api/events/{hot_event_id}", headers=cust_headers).json()["data"]
        confirmed_201 = sum(1 for s, _, _ in hot_results if s == 201)
        rejected_409 = sum(1 for s, _, _ in hot_results if s == 409)
        unexpected_hot = sum(1 for s, _, _ in hot_results if s not in {201, 409})

        return {
            "endpoint_benchmarks": [
                {
                    "operation": s.operation,
                    "requests": s.requests,
                    "errors": s.errors,
                    "min_ms": s.min_ms,
                    "p50_ms": s.p50_ms,
                    "p95_ms": s.p95_ms,
                    "p99_ms": s.p99_ms,
                    "max_ms": s.max_ms,
                    "mean_ms": s.mean_ms,
                    "rps": s.rps,
                }
                for s in summaries
            ],
            "mixed_load": {
                "workers": 15,
                "total_requests": len(mixed_latencies),
                "ok_responses": mixed_ok,
                "expected_conflicts": mixed_conflict,
                "unexpected_failures": mixed_unexpected,
                "wall_seconds": round(mix_wall, 3),
                "p50_ms": mix_summary.p50_ms,
                "p95_ms": mix_summary.p95_ms,
                "max_ms": mix_summary.max_ms,
                "rps": mix_summary.rps,
            },
            "hot_event_storm": {
                "initial_seats": 10,
                "concurrent_threads": 20,
                "confirmed_201": confirmed_201,
                "rejected_409": rejected_409,
                "unexpected_status": unexpected_hot,
                "final_seats_available": hot_detail["seats_available"],
                "wall_seconds": round(storm_wall, 3),
                "p50_ms": round(statistics.median([m for _, _, m in hot_results]), 2),
                "max_ms": round(max(m for _, _, m in hot_results), 2),
            },
        }
    finally:
        client.close()


def _check_memory_and_pool(
    engine: Engine, seed_info: dict[str, Any], settings: Settings
) -> dict[str, Any]:
    """Measure heap growth and ensure zero leaked SQLAlchemy pool connections over 30 cycles."""
    from app.database.session import build_session_factory
    from app.database.unit_of_work import SqlAlchemyUnitOfWork
    from app.infrastructure.pdf.reportlab_renderer import ReportLabTicketRenderer
    from app.infrastructure.qr.generator import QrCodePngGenerator
    from app.modules.bookings.repository import SqlAlchemyBookingRepository
    from app.modules.bookings.service import BookingService
    from app.modules.events.repository import SqlAlchemyEventRepository
    from app.modules.media.repository import SqlAlchemyMediaRepository
    from app.modules.tickets.service import TicketService
    from app.modules.users.repository import SqlAlchemyUserRepository

    session_factory = build_session_factory(engine)
    clock = UtcClock()
    signer = HmacTicketSigner(settings=settings)
    renderer = ReportLabTicketRenderer(
        app_name=settings.app_name,
        qr_generator=QrCodePngGenerator(),
    )

    user_id = UUID(seed_info["primary_customer_id"])
    event_id = UUID(seed_info["sample_event_id"])

    def _run_cycle() -> None:
        with session_factory() as session:
            booking_svc = BookingService(
                unit_of_work_factory=lambda s=session: SqlAlchemyUnitOfWork(s),
                booking_repository=SqlAlchemyBookingRepository(session),
                event_repository=SqlAlchemyEventRepository(session),
                clock=clock,
                settings=settings,
            )
            booking = booking_svc.create_booking(user_id=user_id, event_id=event_id, tickets=1)
            ticket_svc = TicketService(
                booking_repository=SqlAlchemyBookingRepository(session),
                event_repository=SqlAlchemyEventRepository(session),
                user_repository=SqlAlchemyUserRepository(session),
                media_repository=SqlAlchemyMediaRepository(session),
                media_storage=None,
                ticket_signer=signer,
                pdf_renderer=renderer,
                clock=clock,
                settings=settings,
            )
            _filename, pdf_bytes = ticket_svc.generate_ticket_pdf(
                booking_id=booking.id,
                user_id=user_id,
            )
            assert len(pdf_bytes) > 500
            booking_svc.cancel_booking(booking_id=booking.id, user_id=user_id)

    # Warm up ReportLab font registration and session caches before measuring steady growth.
    _run_cycle()
    gc.collect()
    tracemalloc.start()
    snap_before = tracemalloc.take_snapshot()

    for _ in range(30):
        _run_cycle()

    gc.collect()
    snap_after = tracemalloc.take_snapshot()
    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    stats = snap_after.compare_to(snap_before, "lineno")
    delta_bytes = sum(stat.size_diff for stat in stats)

    pool = engine.pool
    checked_out = pool.checkedout() if hasattr(pool, "checkedout") else 0
    return {
        "cycles": 30,
        "tracemalloc_current_kib": round(current_bytes / 1024.0, 2),
        "tracemalloc_peak_kib": round(peak_bytes / 1024.0, 2),
        "tracemalloc_delta_kib": round(delta_bytes / 1024.0, 2),
        "pool_checked_out_after": int(checked_out),
    }


def _audit_database_invariants(engine: Engine) -> dict[str, int]:
    _assert_test_database(engine)
    with engine.connect() as conn:
        seat_mismatch = int(
            conn.execute(
                text(
                    "SELECT COUNT(*) FROM events e WHERE e.seats_available != "
                    "(e.total_capacity - COALESCE(("
                    "SELECT SUM(b.tickets) FROM bookings b "
                    "WHERE b.event_id = e.id AND b.status = 'confirmed'"
                    "), 0))"
                )
            ).scalar_one()
        )
        price_mismatch = int(
            conn.execute(
                text("SELECT COUNT(*) FROM bookings WHERE total_price != unit_price * tickets")
            ).scalar_one()
        )
        invalid_seats = int(
            conn.execute(
                text(
                    "SELECT COUNT(*) FROM events "
                    "WHERE seats_available < 0 OR seats_available > total_capacity"
                )
            ).scalar_one()
        )
    return {
        "seat_mismatch_count": seat_mismatch,
        "price_mismatch_count": price_mismatch,
        "invalid_seats_count": invalid_seats,
        "total_violations": seat_mismatch + price_mismatch + invalid_seats,
    }


def _cleanup_test_database(engine: Engine) -> None:
    _assert_test_database(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE booking_idempotency_keys, bookings, events, "
                "media_assets, refresh_sessions, users CASCADE"
            )
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local Evently performance benchmark suite.")
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:8000", help="Target local FastAPI URL"
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Truncate synthetic benchmark data from event_booking_test after reporting",
    )
    args = parser.parse_args()

    test_db_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not test_db_url:
        print("ERROR: TEST_DATABASE_URL environment variable is required.", file=sys.stderr)
        return 1

    settings = Settings(database_url=test_db_url)
    engine = create_engine(
        test_db_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
    )
    try:
        seed_info = _reset_and_seed_dataset(engine)
        explain_plans = _collect_explain_plans(engine, seed_info)
        http_metrics = _run_http_benchmarks(args.base_url, settings, seed_info)
        mem_pool = _check_memory_and_pool(engine, seed_info, settings)
        invariants = _audit_database_invariants(engine)
        if args.cleanup:
            _cleanup_test_database(engine)

        report = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "dataset_scale": {"users": 101, "events": 100, "bookings": 500},
            "explain_plans": explain_plans,
            "http_metrics": http_metrics,
            "memory_and_pool": mem_pool,
            "post_load_invariants": invariants,
            "cleaned_up": bool(args.cleanup),
        }
        print(json.dumps(report, indent=2))
        if invariants["total_violations"] != 0 or mem_pool["pool_checked_out_after"] != 0:
            return 2
        if http_metrics["mixed_load"]["unexpected_failures"] != 0:
            return 2
        if http_metrics["hot_event_storm"]["confirmed_201"] != 10:
            return 2
        if http_metrics["hot_event_storm"]["final_seats_available"] != 0:
            return 2
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
