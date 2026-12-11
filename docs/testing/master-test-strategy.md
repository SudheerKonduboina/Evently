# Master Software Testing & Quality Engineering Strategy (Part 6 — Section 1)

**Project:** Evently (`EventPass`) — Event Ticket Booking System  
**Last Verified:** 2026-12-11  

---

## 1. Test Pyramid & Quality Philosophy

Testing in Evently treats business correctness, PostgreSQL transactional invariants, and security boundaries as first-class engineering deliverables rather than post-hoc metrics:

| Level | Primary Tools | Execution Isolation | What It Proves |
| :--- | :--- | :--- | :--- |
| **Backend Unit** (`tests/unit/`) | `pytest`, `Fake*Repository`, `FakeUnitOfWork`, `FakeClock`, `FakeEmailSender` | Zero DB/network/SMTP; deterministic controlled clock | Domain calculations (`Decimal`), status transitions, strict input schemas, HMAC signing, image validation, email template escaping, failure isolation |
| **Backend API & Security** (`tests/api/`) | FastAPI `TestClient`, `pytest` (`@pytest.mark.api`, `@pytest.mark.security`) | Isolated app instance via `create_app()` dependency overrides & temp dirs | HTTP status codes, JSON error envelopes, RBAC (`403`), IDOR (`404`), CSRF `Origin` checks, cookie `HttpOnly`, rate-limit `429`, secret masking |
| **PostgreSQL Integration & Concurrency** (`tests/integration/`, `tests/concurrency/`) | Live PostgreSQL `17.12`, Alembic `0001`–`0003`, SQLAlchemy `2.0`, `threading.Barrier` | Dedicated `event_booking_test` DB with dedicated `event_test` credentials; explicit `TEST_DATABASE_URL` required (no SQLite fallback) | Migrations, `UNIQUE`/`CHECK`/`FK` constraints, `ILIKE` wildcard escaping, `Asia/Kolkata` calendar bounds, `SELECT ... FOR UPDATE` row locking under 20-thread contention |
| **Frontend Unit, Store & Component** (`src/**/__tests__/`) | `Vitest`, React Testing Library, `user-event`, `MSW`, `@vitest/coverage-v8` | `jsdom` environment, MSW network interception, store resets in `beforeEach` | Form schemas, Zustand session epoch & single-flight refresh, URL filter accumulation (`pendingParamsRef`), `Blob` error decoding, A→B stale navigation guards, `OfflineBanner`, `AppErrorBoundary` |
| **Full-Stack Browser E2E & A11y** (`frontend/e2e/`) | `Playwright` (`Desktop Chromium`, `Pixel 5 Mobile`), `@axe-core/playwright`, `pypdf` | Independent browser contexts (`Customer A`, `Customer B`, `Admin`) against running PostgreSQL + FastAPI + Vite | Real persistence across page reloads, binary PDF + QR verification (`?token=` deep links), multipart WebP image delivery, sold-out seat-addition recovery, WCAG 2.2 AA Axe checks, `320px–1920px` responsive reflow |

---

## 2. Test-Driven Development & Honest Characterization Policy

- **New Behavior & Defects:** Implemented via genuine `Red → Green → Refactor` commits (`test(...)` committed/verified failing first, followed by `feat(...)`/`fix(...)` commit, attributed cleanly with `Co-authored-by: Antigravity <AI@users.noreply.github.com>`).
- **Existing Code Characterization:** Missing boundary tests discovered during Part 6 audits are documented honestly as post-implementation characterization/boundary tests (`test_bookings_service.py`, `test_events_service.py`, `test_media_storage_and_processing.py`, `test_notifications_email.py`) without fabricating Red commits; genuine defects uncovered during test creation (such as `RegisterRequest` accepting 15-space blank passwords) follow full Red → Green remediation.
- **Coverage Target:** ≥90% backend statement/branch coverage (`pytest --cov=app --cov-branch --cov-fail-under=90`) is a **candidate-selected quality target**, not a prescribed Incubyte requirement; tests prioritize boundary conditions, negative cases, and state transitions over empty line execution.

---

## 3. Test Data, Safety & Determinism Controls

- **Synthetic Data Only:** Tests use synthetic UUIDs, `@example.com` / `@example.test` emails, programmatic Pillow/PNG/JPEG/WebP fixtures (`BytesIO`), and deterministic timestamps via `FakeClock`.
- **Database Isolation:** `tests/integration/test_postgres_integration.py` and `tests/concurrency/test_postgres_concurrency.py` require `TEST_DATABASE_URL` and refuse `CHANGE_ME` placeholders, skipping cleanly only when PostgreSQL test credentials are unconfigured (`never` silently targeting development `event_booking`).
- **Browser Context Separation:** Admin, Customer A, and Customer B tests run in separate Playwright contexts with isolated cookie jars and in-memory JWT sessions (`localStorage.length === 0`, `sessionStorage.length === 0`).

---

## 4. Defect & Risk Priority Matrix

| Priority | Category | Covered By |
| :--- | :--- | :--- |
| **P0** | Overselling, negative inventory, double cancellation restoration, IDOR/RBAC bypass, leaked tokens | `test_postgres_concurrency.py`, `test_bookings_api.py`, `test_auth_api.py`, `apiClient.test.ts`, `evently.spec.ts` |
| **P1** | Historical pricing, duplicate event codes, event start boundaries (`now >= event_datetime`), strict integer quantity validation (`bool`/`float` rejected), search filter accuracy | `test_bookings_service.py`, `test_events_service.py`, `test_postgres_integration.py`, `eventsDiscovery.test.tsx` |
| **P2** | Image corruption/EXIF/path containment, PDF Unicode glyphs & QR decoding parity, SMTP failure isolation, JSON `Blob` error decoding, offline/error boundary recovery | `test_media_storage_and_processing.py`, `test_tickets_qr_pdf.py`, `test_notifications_email.py`, `bookingsWorkflow.test.tsx`, `AppAssembly.test.tsx` |

---

## 5. Canonical Execution Commands

```powershell
# Backend static checks & isolated unit suite (no PostgreSQL required)
cd backend
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pytest tests/unit --cov=app --cov-branch --cov-report=term-missing -v

# Backend complete gate with live PostgreSQL (load TEST_DATABASE_URL from .env)
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-branch --cov-fail-under=90 -v

# Frontend static checks, unit/component coverage & build
cd frontend
npm run typecheck
npm run lint
npm run test:coverage
npm run build

# Live Playwright E2E (with PostgreSQL + FastAPI + Vite dev running)
npx playwright test --project=chromium
npx playwright test --project=mobile-chrome --grep "Live Customer"
```
