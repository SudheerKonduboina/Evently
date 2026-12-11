# Stage 1 — Requirement Analysis & Traceability

> **Source Note:** `Event Ticket Booking System Incubyte Assessment.pdf` was not present in the repository at the time of analysis. This analysis traces every mandatory requirement explicitly cited in **AI-SES Parts 1–3** and separates those mandatory assessment requirements from **approved engineering defaults and enhancements**.

---

## 1. Actors & Roles

| Role | Identifier | Capabilities | Restrictions |
| :--- | :--- | :--- | :--- |
| **Guest** | Unauthenticated | Register (`POST /api/auth/register`), Login (`POST /api/auth/login`), Health probes | Cannot browse, search, book, cancel, or manage events |
| **Customer (User)** | `user` | Browse & search upcoming events, view event details, book tickets, view own bookings, cancel own bookings before start, download own confirmed ticket PDFs | Cannot create/update/delete events, add seats, upload images, verify QR codes, or access/cancel another user's bookings/tickets |
| **Administrator** | `admin` | All Customer capabilities plus: create/update/soft-delete events, add seats, upload/remove event images, verify ticket QR tokens | Provisioned strictly via CLI (`scripts/create_admin.py`); **cannot** cancel or download another user's private booking/ticket |

---

## 2. Mandatory Assessment Requirements & Traceability Matrix

| Req ID | Requirement (Plain Language) | Responsible Module | API Endpoint(s) | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| **PRD-AUTH-01** | Public customer registration | `auth`, `users` | `POST /api/auth/register` | Normalized unique email, Argon2id hash, always assigns `user` role, rejects `role`/`is_admin` injection |
| **PRD-AUTH-02** | User login with token issuance | `auth` | `POST /api/auth/login` | Validates credentials, generic `401` on bad email/password, returns signed JWT access token + HttpOnly refresh cookie |
| **PRD-AUTH-03** | Token-based API authentication & RBAC | `core.security`, `api.dependencies` | All protected `/api/*` | Missing/expired/tampered JWT -> `401`; non-admin calling admin endpoint -> `403` |
| **PRD-EVT-01** | Admin creates event with mandatory fields | `events` | `POST /api/events` | Admin-only; persists unique `event_code`, `name`, `venue`, `category`, `event_datetime`, `ticket_price`, `seats_available` (`total_capacity = seats_available`) |
| **PRD-EVT-02** | Unique event code on create & update | `events` | `POST /api/events`, `PUT /api/events/{id}` | Normalized code unique across events; duplicate returns `409 EVENT_CODE_ALREADY_EXISTS`; retaining own code on update allowed |
| **PRD-EVT-03** | Authenticated upcoming event listing | `events` | `GET /api/events` | Excludes past and soft-deleted events; includes sold-out upcoming events; paginated & deterministically sorted |
| **PRD-EVT-04** | Combined event search & filtering | `events` | `GET /api/events/search` | Supports `name`, `venue` (case-insensitive partial), `category`, `date_from`/`date_to`, `min_price`/`max_price` combined via `AND` at DB level |
| **PRD-EVT-05** | Admin updates & deletes events | `events` | `PUT /api/events/{id}`, `DELETE /api/events/{id}` | Admin-only; `PUT` preserves historical booking prices and does not overwrite inventory; `DELETE` soft-deletes if no confirmed bookings (`409` otherwise) |
| **PRD-EVT-06** | Admin adds seats to event | `events` | `POST /api/events/{id}/add-seats` | Admin-only; strict positive integer `seats`; atomically increments `total_capacity` and `seats_available` |
| **PRD-BKG-01** | Authenticated ticket booking | `bookings`, `events` | `POST /api/events/{id}/book` | Strict whole-number `tickets >= 1`; rejects past/started/deleted events and `tickets > seats_available` (`409`); atomically deducts seats & persists booking |
| **PRD-BKG-02** | Historical booking price preservation | `bookings` | `POST /api/events/{id}/book`, `GET /api/bookings/me` | Stores `unit_price` & `total_price = unit_price * tickets` (`Decimal`); unaffected by later event price updates or cancellations |
| **PRD-BKG-03** | View own bookings | `bookings` | `GET /api/bookings/me` | Returns only authenticated user's confirmed & cancelled bookings with historical pricing and eligibility flags |
| **PRD-BKG-04** | Owner-only pre-start cancellation | `bookings`, `events` | `POST /api/bookings/{id}/cancel` | Only booking owner may cancel (even admin blocked with `404`); rejected at/after `event_datetime` (`409`); double-cancel rejected (`409`); atomically restores `seats_available` |
| **PRD-SYS-01** | Persistent relational storage & ACID integrity | `database` | All | PostgreSQL + SQLAlchemy 2.x + Alembic; row-level locking (`SELECT ... FOR UPDATE`) prevents race-condition overbooking & double restoration |

---

## 3. Approved Enhancements & Supporting Capabilities

| Enh ID | Enhancement | Responsible Module | Endpoint(s) / Artifacts | Constraint on Core PRD |
| :--- | :--- | :--- | :--- | :--- |
| **ENH-AUTH-01** | Session restoration, refresh rotation, logout | `auth` | `GET /api/auth/me`, `POST /api/auth/refresh`, `POST /api/auth/logout` | Opaque hashed refresh tokens in PostgreSQL + HttpOnly cookie + reuse family revocation |
| **ENH-AUTH-02** | Controlled admin provisioning CLI | `scripts` | `python -m scripts.create_admin` | Interactive `getpass`; no public admin signup; no silent promotion |
| **ENH-EVT-01** | Event details & admin all-events view | `events` | `GET /api/events/{id}`, `GET /api/admin/events` | Registered after `/api/events/search`; backend computes `status` & `is_bookable` |
| **ENH-BKG-01** | Booking details & optional `Idempotency-Key` | `bookings` | `GET /api/bookings/{id}`, `Idempotency-Key` header | Owner-only (`404` for others); scoped `(user_id, operation, idempotency_key)` |
| **ENH-TKT-01** | On-demand PDF e-ticket & HMAC QR verification | `tickets`, `infrastructure` | `GET /api/bookings/{id}/ticket`, `POST /api/tickets/verify` | 1 PDF + 1 QR per confirmed booking; PDF/QR failures never affect booking/inventory; cancelled bookings fail QR verification |
| **ENH-MED-01** | Event cover image upload, WebP optimization & delivery | `media`, `events` | `POST /api/uploads/event-images`, `DELETE /api/events/{id}/image`, `GET /api/media/events/{media_id}/{cover\|thumbnail}` | Pillow full-decode validation (JPEG/PNG/WebP ≤5 MB, ≤4096×4096), local storage outside app source, orphan cleanup script |
| **ENH-NTF-01** | Post-commit welcome & booking confirmation emails | `notifications`, `infrastructure.email` | `ConsoleEmailSender` / `SMTPEmailSender` / `FakeEmailSender` | Executed post-commit via FastAPI background tasks; email failures never roll back registration or booking |
| **ENH-OBS-01** | Health probes, request correlation, structured logs, rate limiting | `middleware`, `exceptions`, `routers.health` | `GET /api/health/live`, `GET /api/health/ready` | Bounded in-process rate limiter; zero secrets/passwords/tokens in logs or errors |

---

## 4. Non-Functional Requirements

- **Security:** Argon2id (`pwdlib`) password hashing, HS256 JWT (`PyJWT`) with fixed algorithm allowlist, strict Pydantic schemas (`extra="forbid"` where mass-assignment risk exists), RBAC + IDOR protection, parameterized SQLAlchemy queries, security response headers, restricted CORS, bounded request body limits.
- **Data Integrity & Concurrency:** `C = A + Q_confirmed` holds after every committed transaction; consistent lock order (`Event` → `Booking` → supporting records) using `SELECT ... FOR UPDATE`; PostgreSQL `CHECK`, `UNIQUE`, and `FOREIGN KEY` constraints.
- **Precision & Time:** Exact `Decimal` / `NUMERIC` monetary math (`INR` default); timezone-aware `TIMESTAMPTZ` normalized to UTC; injectable server clock for deterministic testing.
- **Observability & Maintainability:** Clean Architecture, strict inward dependencies, `Black`/`Ruff`/`isort` formatting, ≥90% backend branch coverage (`pytest --cov=app --cov-branch`), authentic Red → Green → Refactor commits with AI co-author trailers.

---

## 5. Edge Cases & Business Rules Register

1. **Exact Event Start Time:** At `now >= event_datetime`, booking and cancellation are both forbidden (`409 EVENT_ALREADY_STARTED` / `CANCELLATION_NOT_ALLOWED`).
2. **Ticket/Seat Strictness:** `0`, negative, `float`, `bool` (`true`/`false`), `null`, or string `"2"` must be rejected with `422` without mutating inventory.
3. **Sold-Out Events:** Remain visible in `GET /api/events` with `seats_available: 0`, `status: "sold_out"`, `is_bookable: false`; become bookable again if seats are added or a booking is cancelled prior to start.
4. **Price Changes:** Changing `ticket_price` on an event never alters existing bookings' `unit_price` or `total_price`.
5. **Concurrent Contention:** Two users requesting the final seats serialize on the event row lock; the second sees updated `seats_available` and fails cleanly with `409 INSUFFICIENT_SEATS`. Two concurrent cancellations serialize; the second fails with `409 BOOKING_ALREADY_CANCELLED` and restores zero seats.
6. **Mass Assignment:** Passing `role: "admin"`, `is_admin: true`, `unit_price: "0.01"`, or `user_id` is rejected (`422`).
7. **Post-Commit Side Effects:** Email delivery failure or PDF generation failure never reverts a committed user registration, booking, or seat deduction.

---

## 6. Approved Engineering Defaults & Assumptions Register

| Area | Proposed Default / Assumption | Rationale & Trade-off |
| :--- | :--- | :--- |
| **Currency** | `INR` (`NUMERIC(12,2)` unit, `NUMERIC(18,2)` total) | PRD leaves currency unspecified; `INR` aligns with assessment examples (`₹`). Configurable via `TICKET_CURRENCY`. |
| **Application Timezone** | `Asia/Kolkata` for date-only filter interpretation | DB persists UTC `TIMESTAMPTZ`; date-only search bounds (`date_from`/`date_to`) resolve in `APP_TIMEZONE` and convert to UTC. |
| **Password Policy** | 15–128 characters, Argon2id (`pwdlib`) | High entropy length-based policy without arbitrary symbol rules; memory-hard hashing. |
| **Token Lifetimes** | 15 min access JWT (memory), 7 day refresh (HttpOnly cookie), 30 day max session | Limits stolen access-token window while preserving UX via single-flight refresh rotation. |
| **Event Code Normalization** | `strip().upper()`, `[A-Z0-9_-]`, max 50 chars | Prevents case/whitespace duplicates (`evt-001` == `EVT-001`). |
| **Event Deletion Policy** | Soft-delete (`deleted_at`) if 0 confirmed bookings; `409 EVENT_HAS_ACTIVE_BOOKINGS` otherwise | Protects customer booking history and avoids silent cascades. |
| **Event Rescheduling & Creation** | Past event creation rejected; future rescheduling allowed (cannot move an event with confirmed bookings into the past) | Prevents accidental unbookable events while allowing schedule updates. |
| **Ticket Issuance** | 1 on-demand PDF + 1 HMAC-SHA256 QR per booking (`EventPass` branding) | Simple storage, reflects updated venue/time, zero extra `tickets` table; does not support per-attendee partial check-in. |
| **Media Upload** | 1 cover + 1 thumbnail (WebP 1600px / 480px) from JPEG/PNG/WebP ≤5 MB, ≤4096×4096; local `storage/` | Re-encoding strips EXIF/GPS and mitigates polyglot payloads; no cloud S3 dependency. |
| **Email Delivery** | Post-commit FastAPI `BackgroundTasks` (`console` dev, `smtp` Mailpit/Gmail, `fake` test) | Avoids outbox/worker complexity for local assessment; documented as best-effort (not crash-durable). |
| **Rate Limiting** | In-process bounded sliding/fixed-window limiter | Zero Redis dependency; explicitly documented as single-process only. |
