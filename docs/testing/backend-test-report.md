# Backend Test Report (Part 6 — Sections 1–5, 8 & 10)

**Execution Date:** 2026-12-11  
**Environment:** Windows (`win32`), Python `3.12.1` (`backend\.venv`), FastAPI `0.167.0`, SQLAlchemy `2.0.59`, Alembic `1.20.1`, Pydantic `2.14.4`, PostgreSQL `17.12` (`event_booking_test` & `event_booking`)  
**Static Analysis & Migrations:** `ruff check .` (`All checks passed!`) · `ruff check --select S app` (`All checks passed!`) · `ruff format --check .` (`134 files already formatted`) · `alembic check` (`No new upgrade operations detected.`) · DB audits (`TEST_DB_AUDIT_VIOLATIONS=0`, `DEV_DB_AUDIT_VIOLATIONS=0`)

---

## 1. Isolated Backend Unit Test Suite (`pytest tests/unit`)

Runs completely offline with zero PostgreSQL server, HTTP server, or SMTP server dependencies (`Fake*` repository/UoW/clock/sender test doubles).

- **Collected / Executed:** `77` unit tests (`4` new SQLSTATE/UoW tests added in Part 6 Section 5 via TDD in `tests/unit/test_database_schema.py`)
- **Passed:** `77` | **Failed:** `0` | **Skipped:** `0` (verified within full `109`-test suite run)
- **Service & Schema Coverage Highlights (Full Suite):**
  - `app/modules/auth/schemas.py`: **`100%`** (`RegisterRequest` 15–128 char password boundaries, blank name & all-whitespace password rejection while preserving passphrase spaces)
  - `app/modules/auth/service.py`: **`95%`**
  - `app/modules/events/service.py`: **`100%`**, `events/router.py`: **`100%`**, `events/repository.py`: **`97%`** (`EventService` CRUD, duplicate code normalization, category/price/seat/date-range boundaries, `add_seats`, soft deletion lifecycle)
  - `app/modules/bookings/models.py`: **`100%`**, `bookings/schemas.py`: **`100%`**, `bookings/router.py`: **`98%`**, `bookings/service.py`: **`96%`**, `bookings/repository.py`: **`95%`** (`Decimal` totals, historical price snapshots, exact inventory boundary, started-event rejection at exact `event_datetime`, owner-only cancellation & double-cancellation block, `Idempotency-Key` expiration/conflict)
  - `app/modules/media/service.py` & `schemas.py`: **`100%`** (`Pillow` validation, EXIF transpose, DB-failure file compensation, ACL published vs admin-only unpublished access, `cleanup_orphan_media`)
  - `app/modules/notifications/service.py`: **`100%`** (HTML autoescaping, CRLF header injection guard, disabled toggle skip, SMTP error isolation)
  - `app/modules/tickets/router.py`: **`100%`**, `tickets/service.py`: **`93%`**, `schemas.py`: **`100%`** (Unicode `₹` ReportLab PDF, QR pixel parity, canonical `/admin/verify?token=` URL extraction & tampering rejection)
  - `app/database/unit_of_work.py`: **`100%`** (commit/rollback semantics, SQLSTATE `23505`/`40P01`/`40001`/`55P03` domain mapping both inside `with` blocks and on `commit()`)

*(Note: New behaviors & defect fixes follow strict Red → Green → Refactor commits; verification of pre-existing rules is honestly labeled as boundary/integration/concurrency coverage.)*

---

## 2. Complete Backend Test Suite with Live PostgreSQL (`pytest --cov=app --cov-branch --cov-report=json:coverage.json -q` + `python -m scripts.check_coverage`)

- **Total Tests Collected / Passed:** **`124 passed, 0 failed, 0 skipped`** (`26.97s` at `e98ea31`)
  - **`87`** isolated unit tests (`tests/unit/`, including Section 10 config/logging/email/QR/token/database branch coverage tests)
  - **`18`** FastAPI HTTP API, OpenAPI contract & security boundary tests (`tests/api/`, including CSRF `Referer`, streaming `413` `RequestSizeLimitMiddleware`, and `test_api_postgres_e2e.py` full HTTP → live PostgreSQL workflow with zero repository fakes)
  - **`8`** live PostgreSQL integration, Alembic, constraint & O(1) query-efficiency tests (`tests/integration/test_postgres_integration.py`)
  - **`8`** barrier-synchronized PostgreSQL concurrency, row-lock isolation, `lock_timeout` (`55P03`), AB/BA deadlock (`40P01`) & storm tests (`tests/concurrency/test_postgres_concurrency.py`)
  - **`3`** consolidated OWASP Top 10 / API Security Top 10 regression suites (`tests/security/test_owasp_security_controls.py`)
- **Independent Statement & Branch Coverage (`backend/scripts/check_coverage.py`):**
  - **Statements:** **`2569/2622` (`97.98% >= 90.0%`)**
  - **Branches:** **`371/412` (`90.05% >= 90.0%`)**
  - `app/database/unit_of_work.py`: **`100%`** | `app/exceptions/domain.py`: **`100%`** | `app/middleware/*`: **`98%–100%`** | `app/modules/users/*`: **`100%`** | `app/modules/health/router.py`: **`100%`**

---

## 3. Defects Uncovered & Resolved via Red → Green

1. **`RegisterRequest` & Frontend `registerSchema` Accepted All-Whitespace Secrets:**
   - **Symptom:** A password of 15 space characters (`"               "`) satisfied `min_length=15` and registered cleanly.
   - **Fix (`Red` in `test_auth_security.py` → `Green` in `app/modules/auth/schemas.py` & `frontend/src/features/auth/schemas/auth.schemas.ts`):** Added `validate_non_blank_password` rejecting entirely whitespace passwords while preserving legitimate internal/leading spaces inside multi-word passphrases.
2. **Untranslated Deadlock / Lock-Timeout SQLSTATEs & In-Block UoW Exceptions (`40P01`, `40001`, `55P03`):**
   - **Symptom:** PostgreSQL `OperationalError` / `IntegrityError` raised inside `with SqlAlchemyUnitOfWork(session):` (e.g., on `SELECT ... FOR UPDATE` or `uow.flush()`) bypassed `translate_database_error()`, and PostgreSQL lock/deadlock SQLSTATEs (`40P01`, `40001`, `55P03`) mapped generically as `DatabaseUnavailableError` (`503`) or surfaced as unhandled `500`s.
   - **Fix (`Red` [`bc4550f`] in `tests/unit/test_database_schema.py` → `Green` [`6a3c6e6`] in `app/database/unit_of_work.py`, `app/exceptions/domain.py`, `app/exceptions/handlers.py`):** Introduced `ConcurrencyConflictError` (`409 CONCURRENCY_CONFLICT`), mapped SQLSTATEs `40P01`/`40001`/`55P03` cleanly, and translated exceptions raised inside the `with` block after rollback — verified against real PostgreSQL `SET LOCAL lock_timeout = '100ms'` and AB/BA circular deadlocks in `tests/concurrency/test_postgres_concurrency.py`.
3. **Chunked Request-Body Streaming Overflow Returned `400` Instead of `413` (`e239431`):**
   - **Symptom:** A streaming request without `Content-Length` exceeding `REQUEST_MAX_JSON_BYTES` raised `_PayloadLimitExceeded(Exception)` inside FastAPI's `request.body()`, which FastAPI intercepted and converted into `HTTP 400 BAD_REQUEST`.
   - **Fix:** Subclassed `StarletteHTTPException(status_code=413)` in `app/middleware/request_size.py` so FastAPI propagates it cleanly into centralized `FILE_TOO_LARGE` (`413`) error responses, plus whitespace-only QR input rejection in `app/infrastructure/qr/generator.py`.

---

## 4. API Contracts, Database Constraints & Concurrency Coverage (Part 6 Sections 3–5)

- **Section 3 (FastAPI API & Contracts):** `test_openapi_and_contracts.py` validates `/openapi.json` method & security coverage across all mandatory/supporting endpoints, standardized `405 METHOD_NOT_ALLOWED` & malformed JSON `422` envelopes, server-generated `X-Request-ID` anti-spoofing, and forged `X-Role`/`X-User-Role` rejection; `test_api_postgres_e2e.py` verifies real FastAPI → PostgreSQL end-to-end HTTP flows (health readiness, auth, media ACL, search, idempotent booking & `409` conflict, `Decimal` historical pricing, PDF bytes, IDOR isolation, cancellation restoration, and event soft-delete) with zero fakes.
- **Section 4 (PostgreSQL Database & Migrations):** Verified fail-closed `event_booking_test` target check, `alembic.command.check`, exact `NUMERIC(12,2)`/`NUMERIC(18,2)` arithmetic, raw-SQL enforcement of all `CHECK` constraints (`seats_available >= 0`, `seats_available <= total_capacity`, `ticket_price >= 0`, `tickets >= 1`, `total_price = unit_price * tickets`, `cancelled_at` consistency) and `ON DELETE RESTRICT` foreign keys, plus bounded `O(1)` (`<= 3` queries) listing on `list_my_bookings` via `before_cursor_execute`.
- **Section 5 (PostgreSQL Locking & High Contention):** Verified row-lock isolation (`Event A` `FOR UPDATE` does not delay `Event B`), lock release after transaction rollback, `55P03 lock_timeout` & AB/BA `40P01` deadlock translation, `10` simultaneous cancellations restoring seats once, `20` barrier-synchronized bookings for `10` seats, and a mixed `10`-thread storm (price update + `add_seats` + cancellations + bookings) preserving `total_capacity == seats_available + SUM(confirmed tickets)`.
