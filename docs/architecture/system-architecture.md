# Stage 2 & 3 — Domain Model & System Architecture

---

## 1. Domain Model (Stage 2)

### 1.1 Primary Domain Entities & Responsibilities

| Entity | Owns | Must Never Own / Store |
| :--- | :--- | :--- |
| **User** | Identity (`id`), normalized `email`, `name`, `password_hash`, `role` (`user`/`admin`), `is_active`, audit timestamps | Plaintext passwords, JWT secrets, derived booking counts |
| **RefreshSession** | Session `id`, `user_id`, `token_hash`, `family_id`, `expires_at`, `revoked_at`, `replaced_by_id` | Raw/plaintext refresh tokens |
| **Event** | `id`, normalized `event_code`, `name`, `description`, `venue`, `category`, `event_datetime` (UTC), `ticket_price` (`Decimal`), `total_capacity`, `seats_available`, optional `media_id`, `created_by`, `deleted_at`, derived lifecycle (`upcoming`/`sold_out`/`started`/`deleted`) | Stored `is_sold_out` or `is_past` boolean flags, raw uploaded images |
| **Booking** | `id`, `booking_reference`, `user_id`, `event_id`, `tickets`, historical `unit_price`, `total_price`, `currency`, `status` (`confirmed`/`cancelled`), `booked_at`, `cancelled_at` | Mutable price recalculated after booking, payment card data |
| **BookingIdempotencyKey** | `id`, `user_id`, `operation`, `idempotency_key`, `request_hash`, `booking_id`, `expires_at` | Unscoped global keys across users |
| **MediaAsset** | `id`, `cover_storage_key`, `thumbnail_storage_key`, `content_type`, `size_bytes`, `width`, `height`, `uploaded_by`, `created_at` | Absolute OS filesystem paths, raw untrusted uploads |
| **Ticket (Virtual Concept)** | Derived from `Booking` + `Event` + `User` + HMAC-SHA256 `qr_payload` (`TicketDocumentData` DTO) | Not a separate DB table; validity always verified against `Booking.status` |
| **Notification (Event-Driven)** | Post-commit `WelcomeEmailData` / `BookingConfirmationEmailData` DTOs rendered via Jinja2 | Inventory mutations, DB locks, raw credentials |

### 1.2 Domain Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ REFRESH_SESSION : owns
    USER ||--o{ EVENT : creates
    USER ||--o{ BOOKING : places
    USER ||--o{ MEDIA_ASSET : uploads
    USER ||--o{ BOOKING_IDEMPOTENCY_KEY : scopes
    MEDIA_ASSET ||--o{ EVENT : illustrates
    EVENT ||--o{ BOOKING : receives
    BOOKING ||--o| BOOKING_IDEMPOTENCY_KEY : resolves
```

### 1.3 Business Rule Ownership Mapping

- **Password & Token Validity**: `core.security` (`PasswordHasher`, `TokenProvider`) + `auth.service`
- **Role & Ownership Authorization**: `api.dependencies.authorization` (`require_admin`) + `bookings.policies` (owner-only lookup)
- **Event Code Normalization & Rescheduling**: `events.validators` + `events.service`
- **Inventory Invariant (`C = A + Q_confirmed`)**: `events.models` / `events.service` + `bookings.service` via unified row lock (`SELECT ... FOR UPDATE`)
- **Historical Pricing (`total_price = unit_price * tickets`)**: `bookings.service` (`Decimal`) + PostgreSQL `CHECK` constraints
- **Ticket Signing & Verification**: `infrastructure.qr.signer` (HMAC-SHA256) + `tickets.service` (authoritative DB status check)

---

## 2. System Architecture (Stage 3)

### 2.1 Clean Architecture & Inward Dependency Rule

```mermaid
flowchart TB
    FE["React 19 + Vite + Zustand + Tailwind Frontend"]
    API["Presentation Layer: FastAPI Routers, Middleware, Schemas, Exception Handlers"]
    APP["Application Layer: Domain Services, Policies, Unit of Work"]
    DOM["Domain Layer: Entities, Enums, Exceptions, Protocols"]
    INFRA["Infrastructure Layer: PostgreSQL/SQLAlchemy Repositories, Pillow, ReportLab, QR, SMTP"]

    FE -->|HTTPS / JSON & Binary| API
    API --> APP
    APP --> DOM
    INFRA -.->|implements Protocols| DOM
    APP -->|calls Protocols| INFRA
```

**Strict Dependency Rules:**
- **Routers** handle HTTP parsing, auth dependencies, schema validation, and response envelopes (`SuccessResponse` / `ErrorResponse`). Zero business rules or direct SQL.
- **Services** own all business rules, atomic transaction boundaries (via `UnitOfWork`), clock injection, and post-commit notification dispatch. Zero `FastAPI`, `Request`, `HTTPException`, or raw `smtplib` imports.
- **Repositories** implement explicit `Protocol` interfaces using SQLAlchemy 2.x. Never call `session.commit()` independently.
- **Infrastructure Adapters** (`PasswordHasher`, `TokenProvider`, `LocalMediaStorage`, `PillowImageProcessor`, `ReportLabPdfRenderer`, `HmacQrSigner`, `EmailSender`) sit behind focused `Protocol`s for deterministic unit testing.

### 2.2 Backend Structure (`backend/app/`)

```text
backend/
├── app/
│   ├── main.py                      # ASGI entry point (app = create_app())
│   ├── factory.py                   # create_app(), lifespan, router/middleware/handler wiring
│   ├── core/
│   │   ├── config.py                # Pydantic Settings (fail-fast secret & bounds validation)
│   │   ├── constants.py             # Shared enums/constants (UserRole, EventCategory, etc.)
│   │   ├── logging.py               # JSON structured logger + ContextVar + log sanitization
│   │   ├── request_context.py       # request_id ContextVar & clock protocol
│   │   └── security/                # Argon2id PasswordHasher, PyJWT TokenProvider
│   ├── database/
│   │   ├── base.py                  # Single SQLAlchemy DeclarativeBase
│   │   ├── engine.py                # Sync engine factory (pool_pre_ping, hide_parameters)
│   │   ├── session.py               # sessionmaker & request-scoped session dependency
│   │   └── unit_of_work.py          # Explicit commit/rollback UnitOfWork
│   ├── api/
│   │   ├── dependencies/            # Auth (get_current_user), RBAC (require_admin), services
│   │   ├── middleware/              # Pure ASGI: RequestContext, SecurityHeaders, RequestSize, RateLimit, CORS
│   │   ├── responses.py             # Standard JSON SuccessResponse / ErrorResponse factories
│   │   └── exception_handlers.py    # ApplicationError, RequestValidationError, HTTPException, Exception
│   ├── exceptions/                  # Framework-independent ApplicationError hierarchy & error codes
│   ├── modules/
│   │   ├── auth/                    # router, service, repository, models (RefreshSession), schemas
│   │   ├── users/                   # models (User), repository, schemas, enums
│   │   ├── events/                  # router, service, repository, models, schemas, validators
│   │   ├── bookings/                # router, service, repository, models, schemas, policies
│   │   ├── tickets/                 # router, service, schemas, policies
│   │   ├── media/                   # router, service, repository, models, schemas
│   │   ├── notifications/           # service, schemas, templates (Jinja2 HTML + TXT)
│   │   └── health/                  # router (/api/health/live, /api/health/ready)
│   └── infrastructure/
│       ├── email/                   # EmailSender protocol, ConsoleSender, SMTPSender, FakeSender
│       ├── pdf/                     # ReportLabTicketRenderer + Noto Sans Unicode font loading
│       ├── qr/                      # HmacTicketSigner + qrcode PNG generator
│       ├── storage/                 # LocalMediaStorage (atomic write + traversal guard)
│       └── images/                  # PillowImageValidator & WebP processor (cover + thumb)
├── alembic/                         # Versioned PostgreSQL migrations
├── scripts/                         # create_admin.py, seed_demo_data.py, check_database.py, cleanup_orphan_media.py
└── tests/                           # unit/, integration/, api/, security/, concurrency/, acceptance/
```

### 2.3 Frontend Structure (`frontend/src/`)

```text
frontend/src/
├── app/                             # App.tsx, router.tsx, lazy routes, SessionInitializer
├── components/
│   ├── ui/                          # Badge, Button, Card, Dialog, Input, Select, Skeleton, Spinner, Textarea
│   └── feedback/                    # Alert, AppErrorBoundary, EmptyState, ErrorState, OfflineBanner, PageHeader, Pagination, RouteLoadingFallback, ToastContainer
├── config/
│   └── env.ts                       # Validated public Vite API base URL & app metadata
├── features/
│   ├── auth/                        # LoginPage, RegisterPage, Zod auth.schemas, auth.service
│   ├── events/                      # EventsDiscoveryPage, EventDetailsPage, EventCard, events.service
│   ├── bookings/                    # BookEventDialog, MyBookingsPage, BookingDetailsPage, bookings.service
│   └── admin/                       # AdminDashboardPage, AdminEventsPage, AdminEventFormPage, AdminVerifyTicketPage
├── layouts/                         # AuthLayout, CustomerLayout, AdminLayout
├── pages/                           # ForbiddenPage, NotFoundPage
├── routes/                          # ProtectedRoute, AdminRoute, GuestRoute, paths.ts
├── services/
│   └── apiClient.ts                 # Centralized Axios instance, single-flight refresh, error normalization
├── stores/
│   ├── auth.store.ts                # Zustand memory-only accessToken, sessionEpoch, logout cleanup
│   └── ui.store.ts                  # Notification toast queue & UI state
├── test/                            # Vitest setup + MSW handlers
└── utils/                           # formatters.ts (INR, IST Asia/Kolkata), media.ts, errors.ts
```

**Frontend Import Direction:** `Pages & Layouts → Feature Components / Shared UI → Stores & Services → services/apiClient.ts`.

---

## 3. Cross-Cutting Middleware & Operational Strategy

1. **Middleware Execution Order (outermost → innermost):**
   `CORSMiddleware` → `SecurityHeadersMiddleware` → `RequestContextMiddleware` (assigns `X-Request-ID`, logs duration) → `RequestSizeLimitMiddleware` → Router + `RateLimit` dependencies → Centralized Exception Handlers.
   *(Wrapping with `CORSMiddleware` ensures `413`, `429`, and `500` responses also include approved CORS headers.)*
2. **Configuration:** Single typed `Settings` (`pydantic-settings`). Rejects `CHANGE_ME` secrets, non-positive limits, or invalid SMTP TLS configurations at startup.
3. **Logging:** Structured JSON to stdout via Python `logging`. Uses an allowlist of operational fields (`event`, `request_id`, `user_id`, `booking_id`, `event_id`, `duration_ms`, `error_code`), masks emails (`c***@example.com`), strips control characters, and **never** logs passwords, hashes, JWTs, refresh tokens, cookies, or DB/SMTP credentials.

---

## 4. High-Level Runtime Context, Security Boundaries & Use Cases (Part 7 — Section 2)

### 4.1 System Context & Local Runtime Topology *(Current local implementation)*

```mermaid
flowchart TB
    User["Customer / Administrator (Browser)"]
    subgraph LocalHost["Local Workstation"]
        SPA["React 19 SPA (Vite :5173)"]
        API["FastAPI Modular Monolith (:8000)"]
        PG[("PostgreSQL 17.12 (:5432)")]
        FS[("Local Media Dir (storage/event_images)")]
    end
    SMTP["SMTP Server (Optional; Console/Fake in local dev)"]

    User -->|UI interaction| SPA
    SPA -->|HTTP/JSON + Bearer JWT + HttpOnly Cookie| API
    API -->|SQLAlchemy 2.x + psycopg| PG
    API -->|Pillow WebP Cover + Thumbnail| FS
    API -.->|Post-commit BackgroundTasks| SMTP
```

### 4.2 Actor Use Case Overview

```mermaid
flowchart LR
    Guest["Guest"]
    Customer["Customer (user)"]
    Admin["Administrator (admin)"]

    subgraph Evently["Evently Capabilities"]
        UC_Reg(["Register & Login"])
        UC_Browse(["Browse & Search Events"])
        UC_Book(["Book Tickets & Download PDF"])
        UC_Cancel(["Cancel Own Booking"])
        UC_Events(["Create, Update & Soft-Delete Events"])
        UC_Seats(["Add Seats & Upload Images"])
        UC_Verify(["Verify QR Tickets"])
    end

    Guest --> UC_Reg
    Customer --> UC_Browse
    Customer --> UC_Book
    Customer --> UC_Cancel
    Admin --> UC_Events
    Admin --> UC_Seats
    Admin --> UC_Verify
```

*(Note: Administrator privileges grant event, inventory, media, and QR verification routes—they never bypass object-level ownership on `GET /api/bookings/{id}`, `POST /api/bookings/{id}/cancel`, or `GET /api/bookings/{id}/ticket`, enforced in `SqlAlchemyBookingRepository.get_by_id_and_owner`.)*

---

## 5. Verified Critical Sequences & State Models

### 5.1 Atomic Booking, Rollback & Post-Commit Email Notification *(Current implementation)*

```mermaid
sequenceDiagram
    actor User
    participant UI as React Booking Dialog
    participant API as FastAPI bookings/router.py
    participant Svc as BookingService
    participant DB as PostgreSQL (events, bookings)
    participant Notify as BackgroundTasks Email

    User->>UI: Select quantity & confirm
    UI->>API: POST /api/events/{id}/book (Bearer JWT, optional Idempotency-Key)
    API->>Svc: create_booking_with_status(user_id, event_id, tickets)
    Svc->>DB: BEGIN TRANSACTION
    Svc->>DB: SELECT ... FROM events WHERE id = :eid AND deleted_at IS NULL FOR UPDATE
    DB-->>Svc: Locked Event row (seats_available, ticket_price, event_datetime)

    alt now >= event_datetime or tickets > seats_available
        Svc->>DB: ROLLBACK
        Svc-->>API: ApplicationError (409 EVENT_ALREADY_STARTED / INSUFFICIENT_SEATS)
        API-->>UI: Standardized 409 JSON error
    else Eligible & seats available
        Svc->>Svc: Decimal total_price = ticket_price * tickets
        Svc->>DB: INSERT bookings (status='confirmed') & optional idempotency key
        Svc->>DB: UPDATE events SET seats_available = seats_available - tickets
        Svc->>DB: COMMIT
        Svc-->>API: (Booking, is_new_booking=True)
        API--)Notify: Queue post-commit confirmation email (isolated try/except)
        API-->>UI: 201 Created BookingResponse
    end
```

### 5.2 Owner-Only Cancellation (`Event -> Booking` Lock Order)

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI bookings/router.py
    participant Svc as BookingService.cancel_booking
    participant DB as PostgreSQL

    User->>API: POST /api/bookings/{id}/cancel
    API->>Svc: cancel_booking(booking_id, user_id)
    Svc->>DB: Check owner existence (404 if absent or owned by another user)
    Svc->>DB: BEGIN TRANSACTION
    Note over Svc,DB: Consistent Lock Order: Events -> Bookings
    Svc->>DB: SELECT ... FROM events FOR UPDATE
    Svc->>DB: SELECT ... FROM bookings FOR UPDATE
    alt status == 'cancelled' or now >= event_datetime
        Svc->>DB: ROLLBACK
        Svc-->>API: 409 BOOKING_ALREADY_CANCELLED / CANCELLATION_NOT_ALLOWED
    else Confirmed & before start
        Svc->>DB: UPDATE bookings SET status='cancelled', cancelled_at=now
        Svc->>DB: UPDATE events SET seats_available = seats_available + booking.tickets
        Svc->>DB: COMMIT
        Svc-->>API: 200 OK CancelBookingResponse
    end
```

### 5.3 Illustrative Row-Lock Concurrency Serialization *(Conceptual trace; verified in `test_postgres_concurrency.py`)*

```mermaid
sequenceDiagram
    participant A as Customer A (4 seats)
    participant B as Customer B (4 seats)
    participant DB as PostgreSQL (seats_available = 5)

    A->>DB: BEGIN + SELECT ... FOR UPDATE (acquires lock, sees 5)
    B->>DB: BEGIN + SELECT ... FOR UPDATE (waits on row lock)
    A->>DB: UPDATE seats_available = 1 + INSERT booking + COMMIT
    DB-->>A: 201 Created
    DB-->>B: Lock released (B sees seats_available = 1)
    B->>DB: ROLLBACK
    DB-->>B: 409 INSUFFICIENT_SEATS
```

### 5.4 Domain & Client State Machines

```mermaid
stateDiagram-v2
    [*] --> Confirmed: POST /events/{id}/book committed
    Confirmed --> Cancelled: POST /bookings/{id}/cancel by owner before start
    Cancelled --> [*]
```

```mermaid
stateDiagram-v2
    [*] --> Initializing: App boot (POST /auth/refresh cookie)
    Initializing --> Authenticated: Refresh succeeded (JWT stored in Zustand RAM)
    Initializing --> Unauthenticated: 401 / No session
    Unauthenticated --> Authenticated: POST /auth/login
    Authenticated --> Unauthenticated: Logout or refresh expiry (clears sessionEpoch)
```

---

## 6. Low-Level Design (LLD) & Craftsmanship Mapping

| Capability / Module | Primary Files | Core Invariant / Design Choice | Verification Evidence |
| :--- | :--- | :--- | :--- |
| **Auth & Session Rotation** | `modules/auth/{router,service,repository,models}.py`, `core/security/` | Argon2id (`pwdlib`), short-lived HS256 JWT + SHA-256 hashed refresh token rotation (`family_id` revocation on reuse). | `test_auth_security.py`, `test_auth_api.py` |
| **Event CRUD & Search** | `modules/events/{router,service,repository,models,schemas}.py` | Normalized uppercase `event_code`, derived lifecycle status, escaped `ILIKE` filters, `Asia/Kolkata` inclusive date-range conversion. | `test_events_service.py`, `test_postgres_integration.py` |
| **Booking & Cancellation** | `modules/bookings/{router,service,repository,models,schemas}.py`, `database/unit_of_work.py` | `StrictInt` quantity, `Decimal` totals, pessimistic `FOR UPDATE` (`Event -> Booking`), SQLSTATE `40P01`/`40001`/`55P03` -> `409 CONCURRENCY_CONFLICT`. | `test_bookings_service.py`, `test_postgres_concurrency.py` |
| **PDF & QR Tickets** | `modules/tickets/{router,service,schemas}.py`, `infrastructure/{pdf,qr}/` | On-demand ReportLab A4 PDF + HMAC-SHA256 QR token verification checked dynamically against committed `Booking.status`. | `test_tickets_qr_pdf.py` |
| **Media & Email Isolation** | `modules/media/`, `modules/notifications/`, `infrastructure/{images,storage,email}/` | Magic-byte & dimension validation, EXIF strip, WebP encoding + DB failure file cleanup compensation; SMTP runs strictly post-commit in `BackgroundTasks`. | `test_media_uploads.py`, `test_notifications_email.py` |

- **TDD & Refactoring Evidence:** Lock/deadlock SQLSTATE translation followed documented `Red` (`bc4550f`) → `Green` (`6a3c6e6`) commits; dependency inversion uses Python `Protocol`s in `modules/*/protocols.py` without speculative multi-backend abstractions; client JWT remains strictly in Zustand RAM (`auth.store.ts`, `0` Web Storage keys).
