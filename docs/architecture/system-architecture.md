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
├── app/                             # App shell, router setup, ErrorBoundary, session initializer
├── components/
│   ├── common/                      # Button, Input, Badge, Card, Modal, Pagination, SearchBar, EmptyState, Skeleton
│   ├── layout/                      # Navbar, Sidebar, PageContainer
│   └── feedback/                    # ErrorAlert, RetryState, Toast
├── features/
│   ├── auth/                        # api/, pages/ (Login, Register), store/ (Zustand memory token), guards/
│   ├── events/                      # api/, pages/ (Dashboard, EventDetail), components/ (EventCard, Filters)
│   ├── bookings/                    # api/, pages/ (MyBookings, BookingDetail, BookingConfirm), store/
│   ├── admin/                       # api/, pages/ (AdminEvents, EventFormPage, VerifyTicketPage)
│   └── media/                       # api/, components/ (ImageUploader, ImagePreview, ImageFallback)
├── lib/
│   └── api-client.ts                # Centralized Axios instance, single-flight refresh, error normalization
├── types/                           # TypeScript contracts mirroring backend schemas
└── utils/                           # Formatting (INR, local dates), safe error message mapping
```

**Frontend Import Direction:** `Pages → Feature Components → Shared Components → Hooks → Feature API → lib/api-client.ts`.

---

## 3. Cross-Cutting Middleware & Operational Strategy

1. **Middleware Execution Order (outermost → innermost):**
   `CORSMiddleware` → `RequestSizeLimitMiddleware` → `RequestContextMiddleware` (assigns `X-Request-ID`, logs duration) → `SecurityHeadersMiddleware` → `RateLimitMiddleware` → FastAPI Router / Exception Handlers.
   *(Wrapping with `CORSMiddleware` ensures even `413`, `429`, and `500` responses include approved CORS headers.)*
2. **Configuration:** Single typed `Settings` (`pydantic-settings`). Rejects `CHANGE_ME` secrets, non-positive limits, or invalid SMTP TLS configurations at startup.
3. **Logging:** Structured JSON to stdout via Python `logging`. Uses an allowlist of operational fields (`event`, `request_id`, `user_id`, `booking_id`, `event_id`, `duration_ms`, `error_code`), masks emails (`c***@example.com`), strips control characters, and **never** logs passwords, hashes, JWTs, refresh tokens, cookies, or DB/SMTP credentials.
