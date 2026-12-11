# Backend Test Report (Part 6 — Sections 1–2)

**Execution Date:** 2026-12-11  
**Environment:** Windows (`win32`), Python `3.12.1` (`backend\.venv`), FastAPI `0.167.0`, SQLAlchemy `2.0.59`, Alembic `1.20.1`, Pydantic `2.14.4`, PostgreSQL `17.12` (`event_booking_test`)  
**Static Analysis:** `ruff check .` (`All checks passed!`) · `ruff format --check .` (`128 files already formatted`)

---

## 1. Isolated Backend Unit Test Suite (`pytest tests/unit --cov=app --cov-branch`)

Runs completely offline with zero PostgreSQL server, HTTP server, or SMTP server dependencies (`Fake*` repository/UoW/clock/sender test doubles).

- **Executed:** `73` unit tests
- **Passed:** `73` | **Failed:** `0` | **Skipped:** `0` (`27.62s`)
- **Service & Schema Unit Coverage Highlights (Unit-Only):**
  - `app/modules/auth/schemas.py`: **`100%`** (`RegisterRequest` 15–128 char password boundaries, blank name & all-whitespace password rejection while preserving passphrase spaces)
  - `app/modules/auth/service.py`: **`93%`**
  - `app/modules/events/service.py`: **`99%`** (`EventService` CRUD, duplicate code normalization, category/price/seat/date-range boundaries, `add_seats`, soft deletion lifecycle)
  - `app/modules/bookings/service.py`: **`96%`**, `schemas.py`: **`100%`** (`Decimal` totals, historical price snapshots, exact inventory boundary, started-event rejection at exact `event_datetime`, owner-only cancellation & double-cancellation block, `Idempotency-Key` expiration/conflict)
  - `app/modules/media/service.py` & `schemas.py`: **`100%`** (Pillow validation, EXIF transpose, DB-failure file compensation, ACL published vs admin-only unpublished access, `cleanup_orphan_media`)
  - `app/modules/notifications/service.py`: **`100%`** (HTML autoescaping, CRLF header injection guard, disabled toggle skip, SMTP error isolation)
  - `app/modules/tickets/service.py`: **`93%`**, `schemas.py`: **`100%`** (Unicode `₹` ReportLab PDF, QR pixel parity, canonical `/admin/verify?token=` URL extraction & tampering rejection)

*(Note: Unit tests added during Part 6 Section 2 audit cleanly separate genuine Red → Green defect fixes — `RegisterRequest` all-whitespace password rejection — from honest post-implementation boundary/characterization tests.)*

---

## 2. Complete Backend Test Suite with Live PostgreSQL (`pytest --cov=app --cov-branch --cov-fail-under=90 -v`)

- **Total Tests Collected / Passed:** **`97 passed, 0 failed, 0 skipped`** (`32.53s`)
  - **`73`** isolated unit tests (`tests/unit/`)
  - **`13`** FastAPI HTTP API & security boundary tests (`tests/api/`)
  - **`6`** live PostgreSQL integration & Alembic tests (`tests/integration/test_postgres_integration.py`)
  - **`5`** barrier-synchronized PostgreSQL concurrency tests (`tests/concurrency/test_postgres_concurrency.py`)
- **Combined Statement + Branch Coverage:** **`93.95%`** (`2606` statements / `112` missed; `402` branches / `58` partial)
  - `app/modules/events/service.py`: **`100%`** | `events/router.py`: **`100%`** | `events/repository.py`: **`96%`**
  - `app/modules/bookings/models.py`: **`100%`** | `bookings/schemas.py`: **`100%`** | `bookings/router.py`: **`98%`** | `bookings/service.py`: **`96%`** | `bookings/repository.py`: **`92%`**
  - `app/modules/auth/schemas.py`: **`100%`** | `auth/service.py`: **`95%`** | `auth/repository.py`: **`91%`** | `auth/router.py`: **`85%`**
  - `app/modules/tickets/router.py`: **`100%`** | `tickets/service.py`: **`93%`**
  - `app/modules/media/service.py`: **`100%`** | `media/router.py`: **`93%`**
  - `app/modules/notifications/service.py`: **`100%`** | `app/modules/users/*`: **`100%`** | `app/modules/health/router.py`: **`100%`**

---

## 3. Defects Uncovered & Resolved via Red → Green

1. **`RegisterRequest` & Frontend `registerSchema` Accepted All-Whitespace Secrets:**
   - **Symptom:** A password of 15 space characters (`"               "`) satisfied `min_length=15` and registered cleanly.
   - **Fix (`Red` in `test_auth_security.py` → `Green` in `app/modules/auth/schemas.py` & `frontend/src/features/auth/schemas/auth.schemas.ts`):** Added `validate_non_blank_password` rejecting entirely whitespace passwords while preserving legitimate internal/leading spaces inside multi-word passphrases.

---

## 4. Remaining Integration & Known Limitations Scope

- **FastAPI `BackgroundTasks` & In-Process Rate Limiter:** Verified via `FakeEmailSender` and `TestClient` (`429 Retry-After`); multi-worker durability would require external outbox/Redis outside current local single-process scope.
- **API Integration Deep Matrix (`Part 6 Section 3+`):** Covered core endpoints and contracts (`13` API tests + `11` PostgreSQL/concurrency suites); any dedicated Part 6 Section 3+ API/security expansions can build cleanly on `tests/api/` and `tests/factories/fakes.py`.
