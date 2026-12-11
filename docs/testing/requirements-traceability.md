# Full-Stack Requirements Traceability & Engineering Handover (Reconciled — Part 6 Section 10)

**Verification Date:** 2026-12-11  
**Classification:** **READY FOR CANDIDATE REVIEW & ASSESSMENT SUBMISSION** *(Local PostgreSQL 17.12 + FastAPI + React 19 + Vite `6.4.6`; see [final-qa-readiness-report.md](./final-qa-readiness-report.md))*  
**Primary Authority:** Incubyte assessment requirements documented in [requirement-analysis.md](../requirements/requirement-analysis.md) (`Event Ticket Booking System Incubyte Assessment.pdf` is not stored directly inside this repository).

---

## 1. Mandatory Functional Requirements Traceability (`FR-001` – `FR-024`)

| ID | Requirement | Backend Implementation | Frontend Implementation | Database / Schema | Automated Verification Evidence | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **FR-001** | Public customer registration | `auth/router.py::register`, `auth/service.py::AuthService.register` | `RegisterPage.tsx`, `auth.schemas.ts` | `users` (`uq_users_email`) | `test_auth_api.py`, `test_postgres_concurrency.py`, `authPages.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-002** | Customer & administrator login | `auth/router.py::login`, `auth/service.py::AuthService.login` | `LoginPage.tsx`, `auth.store.ts` | `users`, `refresh_sessions` | `test_auth_api.py`, `test_postgres_integration.py`, `authPages.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-003** | Token-based authentication (JWT) | `JwtTokenProvider`, `get_current_user` | `auth.store.ts` (`accessToken` memory-only), `apiClient.ts` | N/A (stateless HS256 JWT + hashed refresh cookie) | `test_auth_security.py`, `apiClient.test.ts`, `auth.store.test.ts` | **PASSED** |
| **FR-004** | Protected API & route enforcement | `get_current_user`, `require_admin`, `BookingRepository.get_by_id_and_owner` | `RouteGuards.tsx` (`ProtectedRoute`, `AdminRoute`) | Foreign keys & owner queries | `test_auth_api.py`, `test_bookings_api.py`, `RouteGuards.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-005** | Administrator event creation | `events/router.py::create_event`, `EventService.create_event` | `AdminEventFormPage.tsx` (`mode="create"`) | `events` (`CHECK seats >= 0`) | `test_events_api.py`, `adminWorkflows.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-006** | Upcoming event retrieval | `events/router.py::list_upcoming_events`, `SqlAlchemyEventRepository.list_upcoming` | `EventsDiscoveryPage.tsx`, `EventCard.tsx` | `ix_events_active_datetime` | `test_events_api.py`, `test_postgres_integration.py`, `eventsDiscovery.test.tsx` | **PASSED** |
| **FR-007** | Event search by name | `EventService.search_events`, `SqlAlchemyEventRepository.search` (`ILIKE` escaped) | `EventsDiscoveryPage.tsx` (`nameInput` debounced) | `events.name` | `test_postgres_integration.py`, `eventsDiscovery.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-008** | Event search by venue | `SqlAlchemyEventRepository.search` (`venue` escaped `ILIKE`) | `EventsDiscoveryPage.tsx` (`venueInput` debounced) | `events.venue` | `test_postgres_integration.py`, `eventsDiscovery.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-009** | Event search by category | `EventService.search_events`, `EventCategory` enum | `EventsDiscoveryPage.tsx` (chips & select) | `events.category` | `test_events_api.py`, `eventsDiscovery.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-010** | Event search by date range | `EventService._resolve_date_start` / `_resolve_date_end_exclusive` (`Asia/Kolkata`) | `EventsDiscoveryPage.tsx` (`date_from`, `date_to`) | `events.event_datetime` (`TIMESTAMPTZ`) | `test_postgres_integration.py`, `test_edge_cases_and_failure_isolation.py`, `eventsDiscovery.test.tsx` | **PASSED** |
| **FR-011** | Event search by price range | `EventService.search_events` (`min_price`, `max_price` Decimal) | `EventsDiscoveryPage.tsx` (`min_price`, `max_price`) | `events.ticket_price` (`NUMERIC(12,2)`) | `test_events_api.py`, `eventsDiscovery.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-012** | Administrator event update | `events/router.py::update_event`, `EventService.update_event` | `AdminEventFormPage.tsx` (`mode="edit"`) | `events` (`FOR UPDATE`) | `test_events_api.py`, `test_postgres_integration.py`, `evently.spec.ts` | **PASSED** |
| **FR-013** | Administrator event deletion | `events/router.py::delete_event`, `EventService.delete_event` (soft delete) | `AdminEventsPage.tsx` (delete confirmation modal) | `events.deleted_at` | `test_events_api.py`, `test_postgres_concurrency.py`, `adminWorkflows.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-014** | Customer ticket booking | `bookings/router.py::book_event`, `BookingService.create_booking_with_status` | `BookEventDialog.tsx`, `bookings.service.ts` | `bookings`, `events` (`FOR UPDATE`) | `test_bookings_service.py`, `test_bookings_api.py`, `test_postgres_concurrency.py`, `bookingsWorkflow.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-015** | Administrator seat addition | `events/router.py::add_seats`, `EventService.add_seats` | `AdminEventsPage.tsx` (Add seats dialog) | `events.total_capacity`, `events.seats_available` | `test_events_api.py`, `test_postgres_concurrency.py`, `adminWorkflows.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-016** | Customer booking history | `bookings/router.py::list_my_bookings`, `BookingService.list_my_bookings` | `MyBookingsPage.tsx`, `BookingDetailsPage.tsx` | `bookings` (`ix_bookings_user_booked`) | `test_bookings_api.py`, `bookingsWorkflow.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-017** | Customer booking cancellation | `bookings/router.py::cancel_booking`, `BookingService.cancel_booking` | `MyBookingsPage.tsx` (Cancel dialog) | `bookings.status`, `events.seats_available` | `test_bookings_service.py`, `test_bookings_api.py`, `test_postgres_concurrency.py`, `bookingsWorkflow.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-018** | Responsive React SPA UI | FastAPI CORS & REST API | React 19, Tailwind CSS v4, `CustomerLayout`, `AdminLayout` | N/A | `capture_evidence.mjs` (`320px`–`1920px` zero overflow), `evently.spec.ts` (Desktop + Pixel 5 Mobile + Axe) | **PASSED** |
| **FR-019** | Whole-number quantity selection | `StrictInt` in `CreateBookingRequest` (`ge=1`) | `BookEventDialog.tsx` (`step={1}`, `min={1}`, Zod/integer validation) | `ck_bookings_tickets_positive` | `test_bookings_api.py`, `bookingsWorkflow.test.tsx` | **PASSED** |
| **FR-020** | Sold-out booking prevention | `BookingService` (`seats_available < tickets` -> `409 INSUFFICIENT_SEATS`) | `EventCard.tsx`, `EventDetailsPage.tsx`, `BookEventDialog.tsx` | `ck_events_seats_non_negative` | `test_bookings_api.py`, `test_postgres_concurrency.py`, `eventsDiscovery.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-021** | Past-event booking prevention | `BookingService` (`now >= event.event_datetime` -> `409 EVENT_ALREADY_STARTED`) | `EventDetailsPage.tsx` (`Started` alert/button disabled) | `events.event_datetime` | `test_bookings_service.py`, `test_postgres_integration.py` (`FakeClock`), `eventsDiscovery.test.tsx` | **PASSED** |
| **FR-022** | Eligible cancellation controls | `BookingService._to_view` (`can_cancel` computed authoritatively) | `MyBookingsPage.tsx` (shows Cancel button only when `booking.can_cancel`) | `bookings.status`, `events.event_datetime` | `test_bookings_api.py`, `bookingsWorkflow.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-023** | Administrator management UI | `/api/admin/events`, `/api/events*`, `/api/uploads*`, `/api/tickets/verify` | `AdminDashboardPage`, `AdminEventsPage`, `AdminEventFormPage`, `AdminVerifyTicketPage` | PostgreSQL tables | `adminWorkflows.test.tsx`, `evently.spec.ts` | **PASSED** |
| **FR-024** | Persistent PostgreSQL database | `app/database/engine.py`, `session.py`, `alembic/` (`0001`–`0003`) | End-to-end persistence verified across reloads | PostgreSQL `17.12` (`event_booking` & `event_booking_test`) | `test_postgres_integration.py`, `test_postgres_concurrency.py`, `scripts/check_database.py` | **PASSED** |

---

## 2. Business Rules Traceability (`BR-001` – `BR-016`)

| Rule ID | Business Rule | Enforcing Symbols / DB Constraints | Verification Tests | Status |
| :--- | :--- | :--- | :--- | :--- |
| **BR-001** | Event identifiers are unique | `Event.id` UUID PK (`events_pkey`) | `test_database_schema.py`, `test_postgres_integration.py` | **PASSED** |
| **BR-002** | Event codes are unique | `normalize_event_code()`, `uq_events_event_code` | `test_events_service.py`, `test_postgres_concurrency.py` | **PASSED** |
| **BR-003** | Booking quantity is whole number | `CreateBookingRequest.tickets: StrictInt` | `test_bookings_api.py` (`1.5`, `True`, `"2"` -> `422`) | **PASSED** |
| **BR-004** | Booking quantity ≥ 1 | `CreateBookingRequest` (`ge=1`), `ck_bookings_tickets_positive` | `test_bookings_api.py`, `bookingsWorkflow.test.tsx` | **PASSED** |
| **BR-005** | Quantity ≤ available seats | `BookingService.create_booking_with_status` (`FOR UPDATE`), `ck_events_seats_non_negative` | `test_bookings_service.py`, `test_postgres_concurrency.py` (`20`-thread storm) | **PASSED** |
| **BR-006** | Invalid bookings preserve inventory | UoW rollback on exceptions | `test_bookings_service.py`, `test_postgres_integration.py` | **PASSED** |
| **BR-007** | Started events cannot be booked | `now >= event.event_datetime` (`FakeClock` after lock) | `test_bookings_service.py`, `test_postgres_integration.py` | **PASSED** |
| **BR-008** | Confirmed bookings persist in DB | `SqlAlchemyBookingRepository.add()` + UoW commit | `test_postgres_integration.py`, `evently.spec.ts` | **PASSED** |
| **BR-009** | Historical booking price preserved | `booking.unit_price`, `booking.total_price` snapshot | `test_bookings_service.py`, `test_postgres_integration.py`, `evently.spec.ts` | **PASSED** |
| **BR-010** | Booking identifies user & event | `fk_bookings_user_id_users`, `fk_bookings_event_id_events` | `test_database_schema.py`, `test_postgres_integration.py` | **PASSED** |
| **BR-011** | Booking stores quantity & timestamp | `Booking.tickets`, `Booking.booked_at` | `test_bookings_service.py`, `test_bookings_api.py` | **PASSED** |
| **BR-012** | Status is `confirmed` or `cancelled` | `BookingStatus` enum, `ck_bookings_status_valid` | `test_database_schema.py`, `test_bookings_service.py` | **PASSED** |
| **BR-013** | Only booking owner may cancel | `get_by_id_and_owner(booking_id, user_id)` (`404` for other customer/admin) | `test_bookings_api.py`, `evently.spec.ts` | **PASSED** |
| **BR-014** | Cancellation before event start | `now >= event.event_datetime` -> `CancellationNotAllowedError` (`409`) | `test_bookings_service.py`, `test_postgres_integration.py` | **PASSED** |
| **BR-015** | Cancellation restores seats once | `event.seats_available += booking.tickets` under lock (`Event` → `Booking`) | `test_postgres_concurrency.py`, live Dev DB SQL audit | **PASSED** |
| **BR-016** | Double cancellation forbidden | `booking.status == CANCELLED` -> `409 BOOKING_ALREADY_CANCELLED` | `test_bookings_service.py`, `test_postgres_concurrency.py`, `bookingsWorkflow.test.tsx` | **PASSED** |

---

## 3. Approved Enhancements & Supporting Architecture (`ENH-001` – `ENH-012`)

| ID | Enhancement | Key Files | Verification Summary | Status |
| :--- | :--- | :--- | :--- | :--- |
| **ENH-001/002** | Enterprise UI + 60–30–10 system | `frontend/src/components/ui/*`, `layouts/*` | 6 desktop/mobile screenshots inspected; `0` Axe WCAG violations; `320px–1920px` verified | **PASSED** |
| **ENH-003** | Zustand session & UI state | `stores/auth.store.ts`, `stores/ui.store.ts` | In-memory JWT, `sessionEpoch`, `logout()` toast/refresh cleanup, `localStorage`/`sessionStorage` empty | **PASSED** |
| **ENH-004** | Database-backed admin CLI | `backend/scripts/create_admin.py` | Verified in `test_create_admin.py` and live PostgreSQL provisioning | **PASSED** |
| **ENH-005** | Event media upload & WebP storage | `media/service.py`, `pillow_processor.py`, `local_storage.py`, `AdminEventFormPage.tsx` | JPEG/PNG/WebP validation, EXIF strip & transpose, traversal guard, DB compensation, orphan CLI (`dry-run` verified) | **PASSED** |
| **ENH-006/007** | On-demand PDF e-ticket + HMAC QR | `tickets/service.py`, `reportlab_renderer.py`, `signer.py`, `AdminVerifyTicketPage.tsx` | Unicode `₹` TTF rendering, `pypdf` extraction + QR pixel parity, `?token=` URL extraction & auto-verify, cancelled invalidation | **PASSED** |
| **ENH-008/009** | Post-commit welcome & booking emails | `notifications/service.py`, `smtp_client.py`, `templates/emails/*` | `FakeEmailSender`, `SmtpEmailSender` STARTTLS mock test, CRLF guard, SMTP failure isolation, idempotent replay dedupe | **PASSED** |
| **ENH-010** | Clean Architecture | `backend/app/modules/*`, `infrastructure/*`, `frontend/src/features/*` | Strict router → service → protocol/repo separation verified via unit/API/integration layers | **PASSED** |
| **ENH-011** | ≥90% Backend & Frontend coverage gates | `backend/scripts/check_coverage.py`, `pyproject.toml`, `vite.config.ts` | Backend **`124/124`**: Statements **`98.02%`**, Branches **`90.05%`**; Frontend **`83/83`**: Stmts/Lines **`97.66%`**, Branches **`90.09%`**, Functions **`94.19%`** | **PASSED** |
| **ENH-012** | Resilience & error recovery | `AppErrorBoundary.tsx`, `OfflineBanner.tsx`, `errors.ts`, `EventDetailsPage.tsx`, `BookEventDialog.tsx` | JSON Blob error decoding, `Idempotency-Key` network-uncertainty preservation, `Try Again` boundary, A→B race guard, `pendingParamsRef` filter queue | **PASSED** |

---

## 4. Known Limitations & Non-Executed Optional Scopes

1. **Cross-Browser Matrix:** Automated Playwright suites executed cleanly on **Desktop Chromium** and **Mobile Chrome (Pixel 5)**. **Firefox** and **WebKit** Playwright binaries are not installed in this local environment (`NOT EXECUTED`).
2. **Email Transport in Default Local Config:** Automated suites use `FakeEmailSender` and mocked `smtplib.SMTP`; real inbox delivery requires configuring external SMTP credentials in `backend/.env` and relies on in-process FastAPI `BackgroundTasks` (best-effort, not crash-durable without an outbox worker).
3. **Single-Ticket Verification Semantics:** Each booking generates one PDF and one HMAC-signed QR token representing all reserved seats in that booking (`BOOK-QTY`); verification checks cryptographic integrity + live PostgreSQL `confirmed` status rather than single-use turnstile check-in/redemption.
4. **Frontend Dependency Audit (`npm audit`):** `npm audit --omit=dev --audit-level=moderate` reports `zod <4.6.6` (`high`), while dev-only advisories come from `vitest`/`glob`/`minimatch`/`tinypool`. Upgrading requires a breaking major bump (`zod 4.x`, `vitest 5.x`) and was intentionally deferred per compatibility guidelines; strict server-side Pydantic validation bounds all inputs.
