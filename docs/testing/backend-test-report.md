# Backend Test Report

## Environment

- **Python version:** 3.12.1 (`backend\.venv`)
- **FastAPI / SQLAlchemy / Pydantic:** FastAPI `0.167.0`, SQLAlchemy `2.0.59`, Pydantic `2.14.4`
- **PostgreSQL status:** Not installed / not running on `localhost:5432` during this run
- **Operating system:** Windows
- **Test execution date:** 2026-12-11
- **Static analysis (`ruff check .`):** Passed (`All checks passed!`)

---

## Results (`python -m pytest --cov=app --cov-branch --cov-report=term-missing -v`)

- **Total tests collected:** 76
- **Passed:** 74
- **Failed:** 0
- **Skipped:** 2
  - `tests/integration/test_postgres_integration.py::test_alembic_migrations_and_postgresql_constraints_and_rollback` — skipped because `TEST_DATABASE_URL` / local PostgreSQL is not running.
  - `tests/concurrency/test_postgres_concurrency.py::test_concurrent_bookings_and_cancellations_preserve_inventory_invariant` — skipped because `TEST_DATABASE_URL` / local PostgreSQL is not running.
- **Errors:** 0
- **Execution duration:** 37.22s (in-run pytest duration; 46s total task including Ruff check)

---

## Coverage

- **Combined Statement + Branch Coverage (`--cov=app --cov-branch`):** **88%** (`2564` statements / `244` missed; `390` branches / `73` missed)
- **Module Highlights:**
  - `app/modules/events/router.py`, `app/modules/tickets/router.py`, `app/modules/notifications/service.py`, `app/modules/health/router.py`, `app/schemas/*`, `app/utils/*`: **100%**
  - `app/modules/bookings/router.py`: **96%**, `app/modules/tickets/service.py`: **95%**, `app/modules/auth/service.py`: **94%**, `app/modules/media/router.py`: **93%**, `app/modules/media/service.py`: **91%**
- **Missing Critical Paths Pending Local PostgreSQL:**
  - `SqlAlchemyEventRepository`, `SqlAlchemyBookingRepository`, `SqlAlchemyRefreshSessionRepository`, `SqlAlchemyUserRepository`, `SqlAlchemyMediaRepository` query bodies and real `SELECT ... FOR UPDATE` row locking require a live PostgreSQL instance (`TEST_DATABASE_URL`).

---

## Security Testing Verified

- **Authentication:** Argon2id (`pwdlib`) without truncation; dummy verification on nonexistent emails; JWT `HS256` fixed allowlist, strict claims (`sub`, `iss`, `aud`, `iat`, `exp`, `jti`, `token_type`), expiry rejection, refresh-token reuse family revocation.
- **Authorization & IDOR:** Mass assignment (`role: "admin"`, `is_admin: true`, `unit_price`, `user_id`) rejected (`422`); non-admins blocked from event creation/upload/QR verification (`403`); booking details, cancellation, and PDF download enforced owner-only (`404` for other users including admins); CSRF `Origin` validation enforced on cookie endpoints; unassociated media restricted to admins.
- **Input, Media & Email Safety:** Strict `int` validation rejects booleans/floats/strings on `tickets` and `seats`; Pillow full decode strips EXIF and rejects SVG/GIF/HTML/oversized dimensions; path traversal rejected; CRLF header injection and Jinja2 HTML/SSTI injection verified; secrets/passwords excluded from logs and validation errors.

---

## Known Limitations

1. **PostgreSQL Integration & Concurrency Verification Pending:** `test_postgres_integration.py` and `test_postgres_concurrency.py` are implemented with Alembic `upgrade head` and `threading.Barrier(2)` multi-session workers, but could not execute locally because PostgreSQL is not installed on this host.
2. **In-Process Rate Limiting & Background Email:** Rate-limit counters and FastAPI `BackgroundTasks` are single-process in-memory mechanisms, suitable for local assessment execution and not durable/shared across multiple worker processes.
3. **QR Verification Scope:** Signed QR codes verify authenticity and live booking status (`confirmed` vs. `cancelled`) but do not implement single-use attendee check-in.
