# Evently — Event Ticket Booking System

A full-stack event ticket booking application developed for the **Incubyte Software Craftsperson Apprentice** assessment using **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, **PostgreSQL**, **React 19**, **TypeScript**, **Tailwind CSS v4**, and **Zustand**, emphasizing Clean Architecture, transactional seat-inventory correctness, and Test-Driven Development (`Red → Green → Refactor`).

> **Current Verification Status:**
> - **Live Local Stack:** PostgreSQL `17.12` (isolated `event_booking` development & `event_booking_test` test DBs), FastAPI (`http://localhost:8000`), and React 19 + Vite `6.4.6` (`http://localhost:5173`), with Alembic migrations `0001`–`0003` (`alembic check` clean) and SQL integrity audits (`DEV_DB_AUDIT_VIOLATIONS=0`, `TEST_DB_AUDIT_VIOLATIONS=0`).
> - **Backend Verification:** **`124 passed, 0 failed, 0 skipped`** (`31.16s` with live PostgreSQL) · **Statements: `98.02%` (`2570/2622`)** · **Branches: `90.05%` (`371/412`)** (`>= 90%` independently enforced via `python -m scripts.check_coverage`) · `ruff format --check .`, `ruff check .`, & `ruff check --select S app` clean.
> - **Frontend Verification:** `12` test files (**`83 / 83`** Vitest/RTL/MSW tests passing, `31.37s`) · **Stmts: `97.66%`**, **Branch: `90.09%`**, **Funcs: `94.19%`**, **Lines: `97.66%`** (`>= 90%` enforced in `vitest.config.ts`) · `tsc -b --noEmit`, `eslint .`, & Vite production build (`5.59s`) clean.
> - **Browser E2E & Performance:** Desktop Chromium (**`5 / 5 passed (33.0s)`**) & Mobile Chrome customer lifecycle (**`2 / 2 passed (14.9s)`**) with `@axe-core/playwright` (`0` WCAG violations); local benchmarks (`scripts/benchmark_local.py`) show `0` errors across `EXPLAIN (ANALYZE, BUFFERS)` (`< 0.16 ms`), `15`-worker mixed load (`90/90` OK), `20`-thread storm (`10/10` seats conserved), and `0` leaked pool connections.
> - **Readiness Classification:** **`CONDITIONALLY READY`** — all mandatory requirements verified cleanly; optional mutation testing and Firefox/WebKit binaries were not run locally, and `prompts/` awaits final candidate-exported conversation transcripts before submission.

---

## Table of Contents

- [Overview & Problem Statement](#overview--problem-statement)
- [Features & Role Capabilities](#features--role-capabilities)
- [Application Screenshots](#application-screenshots)
- [Technology Stack](#technology-stack)
- [Business Rules & Concurrency](#business-rules--concurrency)
- [System Architecture & Project Structure](#system-architecture--project-structure)
- [Prerequisites](#prerequisites)
- [Getting Started (Local Setup)](#getting-started-local-setup)
- [API Overview & Interactive Swagger Guide](#api-overview--interactive-swagger-guide)
- [Testing & Coverage](#testing--coverage)
- [Security Considerations](#security-considerations)
- [Troubleshooting & Known Limitations](#troubleshooting--known-limitations)
- [Project Documentation](#project-documentation)
- [My AI Usage](#my-ai-usage)
- [Author & Repository](#author--repository)

---

## Overview & Problem Statement

An event ticket booking platform must coordinate customer discovery, searching, pricing, reservations, and cancellations without letting concurrent requests oversell seats, corrupt historical totals, or expose private bookings. Evently models these guarantees across three layers:

1. **PostgreSQL Integrity:** Relational schema constraints (`CHECK`, `UNIQUE`, `FOREIGN KEY ... ON DELETE RESTRICT`) and pessimistic row locks (`SELECT ... FOR UPDATE`) prevent overselling, negative capacity, duplicate event codes, and double cancellations even under contention.
2. **Modular FastAPI Service Layer:** Framework-independent services enforce strict whole-number ticket quantities (`StrictInt`), exact `Decimal` monetary math, server-authoritative timestamps (`Asia/Kolkata` display / UTC storage), booking ownership (`404` concealment for unauthorized access), and post-commit email isolation.
3. **Responsive React 19 SPA:** Memory-only JWT handling in Zustand with `HttpOnly` refresh cookie rotation (`auth.store.ts`), URL-synchronized search filters, idempotent retry recovery (`Idempotency-Key`), and dedicated Admin event/inventory/QR workflows.

*Context note: Built for the Incubyte Software Craftsperson Apprentice assessment; this project implies no endorsement or production deployment readiness.*

---

## Features & Role Capabilities

### Mandatory Assessment Capabilities (`Implemented and Verified`)
- **Authentication & Protection:** Public customer registration (`role="user"` forced), login with JWT Bearer access token + rotating `HttpOnly` refresh cookie, and backend authorization on every event/booking endpoint.
- **Customer Discovery & Multi-Filter Search:** Upcoming event listing (including visible sold-out events), event details, and combined database search (`name`, `venue`, `category`, `date_from`/`date_to`, `min_price`/`max_price` + sorting/pagination).
- **Atomic Booking & Cancellation:** Whole-number quantity booking (`>= 1`), booking-time historical price snapshot, personal `My Bookings` history, owner-only pre-start cancellation with exact seat restoration, and duplicate-cancellation blocking.
- **Administrator Inventory Management:** Provisioned administrator login (`scripts.create_admin`), unique normalized `event_code` creation & update (rejecting duplicates), soft deletion blocked if confirmed bookings exist, and atomic `add-seats` capacity expansion.

### Candidate-Requested Additional Features (`Implemented and Verified`)
- Unique booking references (`BKG-*`), on-demand **ReportLab PDF e-tickets** embedded with **HMAC-SHA256 QR tokens**, and administrator **QR Verification** (`POST /api/tickets/verify`).
- Administrator multipart **Event Image Upload** (JPEG/PNG/WebP validation, EXIF stripping, WebP cover + thumbnail generation stored on local disk).
- **Welcome & Booking Confirmation Emails** rendered with Jinja2 (`EMAIL_BACKEND=console|smtp|fake`, post-commit `BackgroundTasks` isolation so SMTP errors never roll back bookings).
- Dedicated PostgreSQL persistence + `scripts.cleanup_orphan_media` operational maintenance CLI.

### Role Capability Matrix *(Verified against backend router dependencies & policies)*

| Capability | Guest | Customer (`user`) | Administrator (`admin`) |
| :--- | :---: | :---: | :---: |
| Public Register / Login | Yes | Via logout / session replace | Via logout / session replace |
| Browse Upcoming Events & Search | No | Yes | Yes |
| Book Tickets (`POST /api/events/{id}/book`) | No | Yes | Yes *(as authenticated caller)* |
| View / Cancel / Download **Own** Bookings | No | Yes | Only bookings **owned** by that admin (`404` on others) |
| Create / Update / Soft-Delete Events, Add Seats | No | No | Yes |
| Upload Event Media & Verify Ticket QR | No | No | Yes |

*(Administrator privileges are assigned strictly via `python -m scripts.create_admin`—never via public registration.)*

---

## Application Screenshots

Representative captures taken from the live local stack using synthetic accounts ([Screenshot Evidence Manifest](docs/screenshots/README.md)):

| Login (`1440px`) | Customer Discovery (`1440px`) | Booking Dialog (`1440px`) |
| :---: | :---: | :---: |
| ![Login page](docs/screenshots/login.png) | ![Customer event discovery](docs/screenshots/customer-events.png) | ![Ticket booking dialog](docs/screenshots/booking-dialog.png) |

| My Bookings (`1440px`) | Administrator Dashboard (`1440px`) | Mobile Responsive (`375px`) |
| :---: | :---: | :---: |
| ![Customer my bookings](docs/screenshots/my-bookings.png) | ![Administrator dashboard](docs/screenshots/admin-dashboard.png) | ![Mobile discovery](docs/screenshots/mobile-events.png) |

---

## Technology Stack

| Layer | Technologies & Key Libraries *(Verified from repo manifests)* |
| :--- | :--- |
| **Backend API** | Python `3.12.1`, FastAPI (`>=0.115`), Uvicorn (`>=0.32`), Pydantic v2 (`>=2.10`), `pydantic-settings` |
| **Persistence & DB** | PostgreSQL `17.12`, SQLAlchemy `2.x` (`>=2.0.35`), `psycopg` v3 (`>=3.2.0`), Alembic (`>=1.14.0`) |
| **Auth, Tickets, Media & Mail** | `pwdlib[argon2]`, PyJWT, `reportlab`, `qrcode`, `Pillow`, `python-multipart`, `Jinja2`, `email-validator` |
| **Frontend SPA** | React `19.1.0`, TypeScript `5.8.3`, Vite `6.4.6`, Tailwind CSS `4.1.3`, Zustand `5.0.3`, React Router `7.5.0`, Axios `1.8.4`, React Hook Form `7.56.0`, Zod `3.24.2`, Lucide React |
| **Testing & Quality** | Pytest, `pytest-cov`, HTTPX, `pypdf`, Ruff, Vitest `3.2.7`, React Testing Library, MSW `2.7.5`, Playwright `1.51.1` / `1.66.0`, `@axe-core/playwright`, ESLint |

---

## Business Rules & Concurrency

- **Unique Event Codes:** `event_code` is trimmed and uppercased cleanly and enforced both in service validation and PostgreSQL `UNIQUE (event_code)`.
- **Strict Whole-Number Ticket Quantities:** Requests accept strictly typed integers `>= 1` (`StrictInt`), rejecting `0`, `-1`, `1.5`, `true`, `"2"`, or `null` with HTTP `422` without changing seats.
- **Event Start Boundary:** Events at or past `event_datetime` (`UTC`, displayed in `Asia/Kolkata`) cannot be booked (`409 EVENT_ALREADY_STARTED`) or cancelled (`409 CANCELLATION_NOT_ALLOWED`).
- **Historical Price Snapshot:** `Booking.total_price` (`Decimal`) locks `unit_price * tickets` at booking time and never mutates if an admin edits `ticket_price` later.
- **Owner-Only Cancellation & Double-Cancel Prevention:** Only the creating `user_id` can view details, cancel, or download a booking's PDF (`404` returned to other callers, including admins). Already-cancelled bookings return `409 BOOKING_ALREADY_CANCELLED`.
- **Concurrency Safety:** `BookingService` and `EventService` acquire row locks (`SELECT ... FOR UPDATE`) in consistent lock order (`events` -> `bookings`) inside explicit `SqlAlchemyUnitOfWork` transactions, translating lock/serialization SQLSTATEs (`40P01`, `40001`, `55P03`) to `409 CONCURRENCY_CONFLICT`.

*Illustrative Inventory Walkthrough (Conceptual Business Example — not a test printout):*
- Initial capacity `100` -> Customer A books `3` -> `97` left -> Customer B books `2` -> `95` left -> Admin calls `add-seats` `+10` (`capacity = 110`) -> `105` left -> Customer A cancels `3` -> `108` left.

---

## System Architecture & Project Structure

```mermaid
flowchart LR
    Browser["Browser (Customer / Admin)"] --> SPA["React 19 + Zustand + Tailwind SPA (:5173)"]
    SPA -->|HTTP / JSON + Bearer JWT| API["FastAPI Modular Monolith (:8000)"]
    API --> PG[("PostgreSQL 17.12 (:5432)")]
    API --> FS[("Local Disk Media (storage/event_images)")]
    API -.->|Post-commit BackgroundTasks| Email["Console / SMTP Adapter"]
```

```text
Evently/
├── README.md                  # Reviewer onboarding & project overview
├── backend/
│   ├── app/
│   │   ├── api/               # Auth/RBAC/service DI & error responses
│   │   ├── core/              # Settings config, constants, Argon2id/PyJWT, logging
│   │   ├── database/          # SQLAlchemy Base, engine, session, UnitOfWork
│   │   ├── exceptions/        # Domain error classes & FastAPI handlers
│   │   ├── infrastructure/    # Email, ReportLab PDF, HMAC QR, Pillow WebP, FS storage
│   │   ├── middleware/        # CORS, SecurityHeaders, RequestContext, RequestSizeLimit
│   │   ├── modules/           # Feature modules: auth, users, events, bookings, tickets, media, notifications, health
│   │   └── main.py / factory.py
│   ├── alembic/               # Schema migrations (0001..0003)
│   ├── scripts/               # create_admin.py, seed_demo_data.py, check_database.py, check_coverage.py, benchmark_local.py, cleanup_orphan_media.py
│   ├── tests/                 # unit/, integration/, api/, concurrency/, security/
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements-dev.txt
├── frontend/
│   ├── e2e/                   # Full-stack Playwright Chromium & Mobile Chrome specs
│   ├── src/                   # app/, components/, features/, layouts/, routes/, services/, stores/, utils/
│   ├── .env.example
│   ├── package.json
│   └── vitest.config.ts
├── docs/                      # Architecture, API (+ openapi.json), DB, Security, Perf, Testing, Screenshots, ADRs
└── prompts/                   # AI conversation transparency folder (candidate exports)
```

Detailed sequence, ERD, state-machine, and module LLD diagrams are documented in [system-architecture.md](docs/architecture/system-architecture.md) and [database-design.md](docs/database/database-design.md).

---

## Prerequisites

All project workflows and test suites were verified on **Windows (`win32`)**:
- **Python `3.12+`** (`python --version`)
- **Node.js `20.11+` & npm `10+`** (`node --version && npm --version`)
- **PostgreSQL `16+` / `17+`** (`psql --version`, running locally on port `5432` — no Docker required)
- **Git** (`git --version`)
- **Chromium Browser** (for Playwright E2E via `npx playwright install chromium`)

*(Alternative POSIX shell commands are noted below for convenience, though only Windows execution has been verified in this workspace.)*

---

## Getting Started (Local Setup)

### 1. Clone the Repository

```powershell
git clone https://github.com/SudheerKonduboina/Evently.git
cd Evently
git log -1 --oneline
```

### 2. PostgreSQL Setup (Isolated Dev & Test Databases)

Start PostgreSQL locally (`localhost:5432`) and create two separate roles and databases so integration/concurrency tests never touch development data:

```sql
psql -U postgres -h localhost -p 5432

CREATE ROLE event_app LOGIN;
\password event_app
CREATE DATABASE event_booking OWNER event_app;

CREATE ROLE event_test LOGIN;
\password event_test
CREATE DATABASE event_booking_test OWNER event_test;
```

### 3. Backend Setup & Environment Configuration

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```
*(Linux/macOS alternative — unverified here: `python3 -m venv .venv && source .venv/bin/activate && cp .env.example .env`.)*

Generate two independent URL-safe secrets (never commit real secrets or passwords):
```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Populate `backend/.env` with your local PostgreSQL credentials and generated secrets:

| Variable | Required | Default / Example | Purpose |
| :--- | :---: | :--- | :--- |
| `DATABASE_URL` | Yes | `postgresql+psycopg://event_app:<pass>@localhost:5432/event_booking` | Primary development PostgreSQL URL |
| `TEST_DATABASE_URL` | Tests | `postgresql+psycopg://event_test:<pass>@localhost:5432/event_booking_test` | Isolated PostgreSQL test/benchmark DB URL |
| `JWT_SECRET_KEY` | Yes | `<generated-48-char-secret>` | HS256 JWT access & refresh hashing key (`>=32` chars, not `CHANGE_ME`) |
| `TICKET_SIGNING_SECRET` | Yes | `<separate-48-char-secret>` | HMAC-SHA256 QR token signing key |
| `FRONTEND_ORIGIN` / `CORS_ALLOWED_ORIGINS` | Yes | `http://localhost:5173` | CORS & refresh-cookie CSRF origin allowlist |
| `APP_TIMEZONE` / `TICKET_CURRENCY` | No | `Asia/Kolkata` / `INR` | Date-range filter boundaries & currency (`3`-letter ISO code) |
| `MEDIA_ROOT` | No | `storage/event_images` | Local filesystem root for WebP event cover & thumbnails |
| `RATE_LIMIT_ENABLED` | No | `true` | Single-process rate limiter toggle (`auth/register`, `auth/login`) |
| `EMAIL_ENABLED` / `EMAIL_BACKEND` | No | `false` / `console` | Post-commit notifications (`console`, `smtp`, or `fake`) |

### 4. Migrations, Admin Provisioning & Optional Demo Seed

Run migrations and provision your local administrator interactively:

```powershell
python -m alembic upgrade head
python -m alembic check
python -m scripts.check_database
python -m scripts.create_admin
```
*(Optional)* Populate synthetic upcoming & sold-out sample events (dates relative to current clock; safe to re-run):
```powershell
python -m scripts.seed_demo_data
```

### 5. Frontend Setup

In a second terminal:

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
```

Verified public configuration in `frontend/.env.example`:
- `VITE_API_BASE_URL=http://localhost:8000/api`
- `VITE_APP_NAME=Evently` *(Public build variables only—never place backend secrets or DB credentials in `VITE_*` variables.)*

### 6. Start the Application

- **Terminal 1 (Backend — `http://localhost:8000`):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
  ```
- **Terminal 2 (Frontend — `http://localhost:5173`):**
  ```powershell
  cd frontend
  npm run dev
  ```
- Open **`http://localhost:5173`**, register a customer account, browse/search events, book tickets, inspect `My Bookings`, download PDF tickets, or log in at `/login` with your locally created admin account for `/admin`.

---

## API Overview & Interactive Swagger Guide

Interactive **Swagger UI** is available at **`http://localhost:8000/docs`**, **ReDoc** at **`http://localhost:8000/redoc`**, and the offline exported schema at [docs/api/openapi.json](docs/api/openapi.json).

### Mandatory Endpoints

| Method | Endpoint | Access | Notes |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Guest | Registers customer (`role="user"` enforced; rejects `role` field injection) |
| `POST` | `/api/auth/login` | Guest | Issues Bearer JWT + sets `HttpOnly` refresh cookie (`Path=/api/auth`) |
| `POST` | `/api/events` | Admin | Creates event; rejects duplicate `event_code` (`409`) |
| `GET` | `/api/events` | Authenticated | Lists paginated upcoming non-deleted events |
| `GET` | `/api/events/search` | Authenticated | Combined search (`name`, `venue`, `category`, `date_from`, `date_to`, `min_price`, `max_price`, sort/pagination) |
| `PUT` | `/api/events/{id}` | Admin | Replaces mutable event metadata without overwriting seat inventory |
| `DELETE` | `/api/events/{id}` | Admin | Soft-deletes event (`204`); blocked (`409`) if confirmed bookings exist |
| `POST` | `/api/events/{id}/book` | Authenticated | Reserves whole-number tickets atomically with optional `Idempotency-Key` |
| `POST` | `/api/events/{id}/add-seats` | Admin | Increments `total_capacity` and `seats_available` atomically |
| `GET` | `/api/bookings/me` | Authenticated | Lists caller's booking history with historical prices |
| `POST` | `/api/bookings/{id}/cancel` | Booking Owner | Restores seats pre-start (`404` for non-owners; `409` if already cancelled) |

### Additional Implemented Endpoints
`GET /api/auth/me`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/events/{id}`, `DELETE /api/events/{id}/image`, `GET /api/admin/events`, `GET /api/bookings/{id}`, `GET /api/bookings/{id}/ticket` (`application/pdf`), `POST /api/tickets/verify` (`Admin`), `POST /api/uploads/event-images` (`Admin`), `GET /api/media/events/{media_id}/{variant}` (`image/webp`), `GET /api/health/live`, `GET /api/health/ready`.

Full request/response contracts, error codes, and JSON payloads are documented in [api-specification.md](docs/api/api-specification.md).

---

## Testing & Coverage

*(Project target: `>= 90%` coverage is an internal engineering goal verified independently on backend statements, backend branches, and all 4 frontend V8 metrics—not a numeric Incubyte pass score.)*

### Backend Verification Commands (`backend/`)

```powershell
# Static analysis & security lint
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff check --select S app

# Full backend suite (unit, API, PostgreSQL constraints, concurrency & OWASP security)
# Ensure TEST_DATABASE_URL is exported (must point to event_booking_test, never event_booking)
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-branch --cov-report=json:coverage.json -q
.\.venv\Scripts\python.exe -m scripts.check_coverage

# Optional local performance benchmark & EXPLAIN ANALYZE audit (run with backend in test mode)
.\.venv\Scripts\python.exe -m scripts.benchmark_local --base-url http://127.0.0.1:8000 --cleanup
```

### Frontend & Playwright Verification Commands (`frontend/`)

```powershell
npm run typecheck
npm run lint
npm run test:coverage
npm run build
npx playwright test --project=chromium
npx playwright test --project=mobile-chrome --grep "Live Customer"
```

### Latest Verified Results Summary

| Suite | Executed Command / Scope | Pass / Fail / Skipped | Measured Coverage / Notes |
| :--- | :--- | :--- | :--- |
| **Backend (`pytest`)** | Unit, API, OpenAPI/Postgres E2E, Integration, Concurrency & Security | **`124 / 0 / 0`** (`31.16s`) | **Statements: `98.02%` (`2570/2622`)**, **Branches: `90.05%` (`371/412`)** |
| **Frontend (`vitest`)** | Components, Stores, Route Guards, Error Recovery & MSW Flows | **`83 / 0 / 0`** (`12` files, `31.37s`) | **Stmts: `97.66%`**, **Branch: `90.09%`**, **Funcs: `94.19%`**, **Lines: `97.66%`** |
| **Playwright E2E** | Live FastAPI + PostgreSQL + Vite SPA + Axe WCAG scans | **`5/5` Chromium**, **`2/2` Mobile Customer** | Desktop `33.0s`; Mobile `14.9s`; `0` Axe WCAG violations; FF/WebKit not installed |

Detailed breakdown: [final-qa-readiness-report.md](docs/testing/final-qa-readiness-report.md) · [performance-and-reliability-report.md](docs/performance/performance-and-reliability-report.md).

---

## Security Considerations

- **Password Storage:** `Argon2id` (`pwdlib`), constant-time invalid login mitigation via dummy verification, minimum `15`-character policy (`max 128`, rejects blank secrets).
- **Session Model:** Access JWT stored strictly in Zustand memory (`0` keys in `localStorage`/`sessionStorage`); refresh token stored in `HttpOnly`, `SameSite=Lax` cookie (`Path=/api/auth`) with SHA-256 hash persistence, token rotation, reuse-family revocation, and `Origin`/`Referer` check.
- **Authorization & Privacy:** Role checks (`require_admin`) + object ownership checks (`get_by_id_and_owner` returning `404` on foreign bookings). Ticket PDFs send `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
- **Upload & HTTP Hardening:** `Pillow` format verification (JPEG/PNG/WebP), pixel/dimension/size caps (`5 MB` media / bounded streaming ASGI `RequestSizeLimitMiddleware` returning `413`), EXIF stripping, sanitized UUID storage paths, escaped `ILIKE` filters, and security headers (`nosniff`, `DENY`, `no-referrer`). Full threat review in [threat-model-and-security-report.md](docs/security/threat-model-and-security-report.md).

---

## Troubleshooting & Known Limitations

- **Orphan Media Cleanup CLI:** Preview unreferenced image uploads older than `24h` with `python -m scripts.cleanup_orphan_media`; execute deletion explicitly with `--apply`.
- **`npm run preview` (`http://localhost:4173`) CORS Error:** Default `.env.example` permits `http://localhost:5173`. Add `"http://localhost:4173"` to `CORS_ALLOWED_ORIGINS` in `backend/.env` when testing `vite preview` interactively.
- **Password Rejected During Register (`422`):** Passwords require `15–128` characters and cannot be all whitespace.
- **Known Scope Boundaries ([known-limitations.md](docs/testing/known-limitations.md)):**
  - Single-booking QR verification validates authenticity & live `confirmed` DB state (no single-use turnstile check-in).
  - Emails dispatch post-commit in FastAPI `BackgroundTasks` (best-effort in-process, not durable queue delivery).
  - No payment gateway or refund system (outside scope).
  - Local benchmarks reflect single-machine loopback measurements; Playwright Firefox/WebKit and mutation testing (`mutmut`/`Stryker`) were not executed locally.
  - `npm audit --omit=dev` flags `zod <4.6.6` (`GHSA-mrhx-c7xc-m3w5`); major upgrade to Zod v4 deferred cleanly.

---

## Project Documentation

- **User Guide & Walkthroughs:** [User Manual & Reviewer Demo Guide](docs/user-guide/README.md) · [Screenshot Evidence Manifest](docs/screenshots/README.md)
- **Requirements & Traceability:** [requirement-analysis.md](docs/requirements/requirement-analysis.md) · [requirements-traceability.md](docs/testing/requirements-traceability.md)
- **Architecture & Database:** [system-architecture.md](docs/architecture/system-architecture.md) · [database-design.md](docs/database/database-design.md) · [frontend-architecture.md](docs/architecture/frontend-architecture.md) · [integration-architecture.md](docs/integration/integration-architecture.md) · [backend-handover.md](docs/architecture/backend-handover.md)
- **REST API Reference:** [api-specification.md](docs/api/api-specification.md) · [openapi.json](docs/api/openapi.json)
- **Architecture Decision Records (ADRs):** [ADR-001](docs/decisions/ADR-001-password-hashing-and-jwt.md) · [ADR-002](docs/decisions/ADR-002-event-and-inventory-concurrency.md) · [ADR-003](docs/decisions/ADR-003-tickets-media-and-notifications.md) · [ADR-004](docs/decisions/ADR-004-error-handling-and-observability.md)
- **Testing, Git & AI Transparency:** [QA & Testing Hub](docs/testing/README.md) · [final-qa-readiness-report.md](docs/testing/final-qa-readiness-report.md) · [master-test-strategy.md](docs/testing/master-test-strategy.md) · [backend-test-report.md](docs/testing/backend-test-report.md) · [frontend-test-report.md](docs/testing/frontend-test-report.md) · [e2e-test-report.md](docs/testing/e2e-test-report.md) · [integration-test-report.md](docs/testing/integration-test-report.md) · [performance-and-reliability-report.md](docs/performance/performance-and-reliability-report.md) · [threat-model-and-security-report.md](docs/security/threat-model-and-security-report.md) · [git-and-ai-compliance.md](docs/development/git-and-ai-compliance.md) · [submission-and-interview-guide.md](docs/development/submission-and-interview-guide.md) · [known-limitations.md](docs/testing/known-limitations.md)

---

## My AI Usage

This project was developed with transparent AI assistance (**Antigravity**) under strict human verification, test-first discipline, and local database/browser execution:

- **Where AI Assisted:** Clean Architecture module scaffolding, SQLAlchemy/Alembic schema design, FastAPI routers/services, React 19 UI + Zustand state management, unit/integration/concurrency/MSW/Playwright tests, local benchmark tooling, OpenAPI/architecture diagrams, and documentation formatting.
- **TDD & Commit Attribution:** All `81` commits carry explicit `Co-authored-by: Antigravity <AI@users.noreply.github.com>` trailers, preserving verified `Red → Green → Refactor` pairs (such as `bc4550f` → `6a3c6e6` for PostgreSQL lock/deadlock translation) without fabricating retrospective commit histories.
- **Candidate Verification & Corrections:** Every endpoint, PostgreSQL `CHECK` constraint, `SELECT ... FOR UPDATE` lock trace, coverage threshold (`98.02%` / `90.05%` backend; `97.66%` / `90.09%` frontend), and Playwright E2E flow (`5/5` Desktop Chromium, `2/2` Mobile Customer) was verified by actually executing the commands locally and fixing genuine defects (e.g., rejecting all-whitespace passwords, translating `40P01`/`55P03` SQLSTATE conflicts, and fixing streamed `413` middleware handling).
- **AI Conversation History:** Raw session transcripts belong in [`prompts/`](prompts/README.md) with credentials and local secrets redacted (currently `prompts/` contains only `prompts/README.md` awaiting candidate export).
- **Candidate Personal Reflection *(to be completed by candidate prior to submission)*:**
  - *How AI helped vs. where I intervened and corrected behavior:* `[Candidate reflection here]`
  - *Key architectural/security invariants I reviewed and can explain independently:* `[Candidate reflection here]`

---

## Author & Repository

- **Author:** Sudheer Konduboina
- **Repository:** `https://github.com/SudheerKonduboina/Evently.git`
