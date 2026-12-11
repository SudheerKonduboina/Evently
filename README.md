# Evently (EventPass) — Event Ticket Booking System

A full-stack Event Ticket Booking System built with **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, **PostgreSQL**, **React 19**, **TypeScript**, **Tailwind CSS v4**, and **Zustand**, following Clean Architecture, Test-Driven Development (`Red → Green → Refactor`), and strict security/transactional invariants.

> **Current Status (Parts 1–6 Complete — Performance, QA & Readiness Verified):**
> - **Live Infrastructure:** Local PostgreSQL `17.12` (isolated `event_booking` dev & `event_booking_test` test DBs), FastAPI (`http://127.0.0.1:8000`), and React 19 + Vite (`http://localhost:5173`) running cleanly with Alembic `0001`–`0003` applied (`alembic check` clean) and demo seed/admin provisioned (`DEV_DB_AUDIT_VIOLATIONS=0`, `TEST_DB_AUDIT_VIOLATIONS=0`).
> - **Backend Quality Gate:** **`124 passed, 0 failed, 0 skipped`** (`31.16s`, `0` skipped with live `TEST_DATABASE_URL` PostgreSQL), enforcing independent **Statements `98.02%` (`>= 90%`)** and **Branches `90.05%` (`>= 90%`)** via `python -m scripts.check_coverage`; `ruff format --check`, `ruff check`, & `ruff check --select S app` clean (`134` files).
> - **Frontend Quality Gate:** `12` test files (**`83 / 83`** Vitest/RTL/MSW tests passing, **`97.66%`** statements/lines, **`90.09%`** branches, **`94.19%`** functions — `>= 90%` thresholds enforced in `vitest.config.ts`), `0` TypeScript errors, `0` ESLint errors, Vite production build verified (`5.59s`), `vite preview :4173` (`DOMContentLoaded: 61.1 ms`, `FCP: 92 ms`, `0 px` overflow).
> - **Live Browser E2E, Performance & Concurrency:** Desktop `chromium` (**`5 / 5 passed (33.0s)`**) and Pixel 5 `mobile-chrome` customer flow (**`2 / 2 passed (14.9s)`**) pass with `@axe-core/playwright` (`0` WCAG violations); local API/PostgreSQL benchmark suite (`scripts/benchmark_local.py`) passes `EXPLAIN (ANALYZE, BUFFERS)` checks (`< 0.16 ms`), `15`-worker mixed load (`90/90` OK), `20`-thread contention storm (`10/10` seats conserved), and steady-state zero connection leaks (`pool_checked_out_after = 0`).

---

## Engineering Documentation

- **Stage 1 — Requirements & Traceability:** [requirement-analysis.md](docs/requirements/requirement-analysis.md)
- **Stage 2 & 3 — Domain Model & Clean Architecture:** [system-architecture.md](docs/architecture/system-architecture.md)
- **Stage 4 — PostgreSQL Schema, Constraints & Locking:** [database-design.md](docs/database/database-design.md)
- **Stage 5 — REST API Contract & Error Registry:** [api-specification.md](docs/api/api-specification.md)
- **Stage 6 & Part 6 — Master Testing Strategy, Backend Tests & Handover Reports:**
  - [master-test-strategy.md](docs/testing/master-test-strategy.md)
  - [backend-test-report.md](docs/testing/backend-test-report.md)
  - [backend-handover.md](docs/architecture/backend-handover.md)
- **Stage 7 & Part 5 — Frontend, Full-Stack Integration, Traceability & Handover:**
  - [requirements-traceability.md](docs/testing/requirements-traceability.md) (`FR-001..FR-024`, `BR-001..BR-016`, `ENH-001..ENH-012`)
  - [integration-architecture.md](docs/integration/integration-architecture.md)
  - [integration-test-report.md](docs/testing/integration-test-report.md)
  - [frontend-architecture.md](docs/architecture/frontend-architecture.md)
  - [frontend-test-report.md](docs/testing/frontend-test-report.md)
  - [e2e-test-report.md](docs/testing/e2e-test-report.md)
  - [threat-model-and-security-report.md](docs/security/threat-model-and-security-report.md)
  - [performance-and-reliability-report.md](docs/performance/performance-and-reliability-report.md)
  - [final-qa-readiness-report.md](docs/testing/final-qa-readiness-report.md)
  - [known-limitations.md](docs/testing/known-limitations.md)
- **Architecture Decision Records (ADRs):**
  - [ADR-001: Password Hashing, JWT & Refresh Sessions](docs/decisions/ADR-001-password-hashing-and-jwt.md)
  - [ADR-002: Event Lifecycle, Soft Deletion & Concurrency Control](docs/decisions/ADR-002-event-and-inventory-concurrency.md)
  - [ADR-003: On-Demand Tickets, Local Media & Post-Commit Emails](docs/decisions/ADR-003-tickets-media-and-notifications.md)
  - [ADR-004: Centralized Exceptions, Logging & Observability](docs/decisions/ADR-004-error-handling-and-observability.md)

---

## Full-Stack Local Setup (Windows PowerShell)

### 1. Backend & PostgreSQL Setup

1. **Install & start PostgreSQL** on `localhost:5432`, then create the isolated dev and test databases:
   ```sql
   CREATE ROLE event_app LOGIN;
   CREATE DATABASE event_booking OWNER event_app;
   CREATE ROLE event_test LOGIN;
   CREATE DATABASE event_booking_test OWNER event_test;
   \password event_app
   \password event_test
   ```
2. **Create virtual environment & install dependencies:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   Copy-Item .env.example .env
   ```
3. **Generate secure secrets** and place them in `backend\.env` for `JWT_SECRET_KEY` and `TICKET_SIGNING_SECRET`:
   ```powershell
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
4. **Apply Alembic migrations, verify DB connectivity, provision an admin, and seed demo data:**
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\python.exe -m scripts.check_database
   .\.venv\Scripts\python.exe -m scripts.create_admin
   .\.venv\Scripts\python.exe -m scripts.seed_demo_data
   ```
5. **Run backend tests & static checks:**
   ```powershell
   .\.venv\Scripts\ruff.exe check .
   .\.venv\Scripts\python.exe -m pytest --cov=app --cov-branch --cov-report=term-missing -v
   ```
6. **Start FastAPI:**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```
   Swagger UI: `http://localhost:8000/docs` · Liveness: `http://localhost:8000/api/health/live` · Readiness: `http://localhost:8000/api/health/ready`

### 2. Frontend Setup (`Node.js v20.11.0+`, `npm 10+`)

1. **Install frontend dependencies and create local config:**
   ```powershell
   cd frontend
   npm ci
   Copy-Item .env.example .env.local
   ```
   *(Required variable: `VITE_API_BASE_URL=http://localhost:8000/api`; optional: `VITE_APP_NAME=Evently`. Note: `VITE_*` values are embedded in the client bundle and must never hold private secrets.)*
2. **Run frontend dev server (`http://localhost:5173`):**
   ```powershell
   npm run dev
   ```
3. **Run frontend quality gates & coverage:**
   ```powershell
   npm run typecheck
   npm run lint
   npm run test:coverage
   npm run build
   npm run preview
   ```
4. **Run full-stack Playwright E2E tests** *(with PostgreSQL + FastAPI + Vite dev running)*:
   ```powershell
   npm run test:e2e
   ```

---

## Live Application Screenshots

Representative desktop and mobile captures from the running local full-stack application (`docs/screenshots/`):

| Customer Discovery (1440px) | Administrator Dashboard (1440px) | Mobile Responsive (375px) |
| --- | --- | --- |
| ![Customer Discovery](docs/screenshots/customer-events.png) | ![Administrator Dashboard](docs/screenshots/admin-dashboard.png) | ![Mobile Discovery](docs/screenshots/mobile-events.png) |

Additional verified captures: [Login](docs/screenshots/login.png) · [Booking Dialog](docs/screenshots/booking-dialog.png) · [My Bookings](docs/screenshots/my-bookings.png).

---

## Known Limitations & Operational Commands

- **Orphan Media Cleanup CLI:** Preview unreferenced uploads (`>24h` grace period) with `python -m scripts.cleanup_orphan_media`, and execute deletion explicitly with `--apply`.
- **Single-Booking QR Semantics:** Each confirmed booking generates one PDF ticket and one HMAC-SHA256 QR token for all reserved seats (`tickets` count). `/api/tickets/verify` verifies authenticity and live `confirmed` status in PostgreSQL; turnstile check-in / single-use redemption is out of scope.
- **Email Delivery Guarantees:** Notifications dispatch post-commit via FastAPI `BackgroundTasks` (`console` / `smtp` / `fake`) — SMTP failures never roll back registrations or bookings, though in-process background tasks are best-effort.
- **Browser Compatibility:** Automated Playwright verification ran against Chromium (Desktop + Pixel 5 emulation); Firefox/WebKit binaries are not installed in the local test environment.

---

## Troubleshooting

- **CORS error on `npm run preview` (`http://localhost:4173`):** Add `"http://localhost:4173"` to `CORS_ALLOWED_ORIGINS` in `backend/.env` and restart FastAPI.
- **Port conflict (`5173` or `8000`):** Ensure no stale dev process holds the port (`vite.config.ts` enforces `strictPort: true` so API origin mismatches fail loudly).
- **Registration password rejected:** Both frontend Zod validation and backend Pydantic enforce a minimum of **15 characters** (max 128) for customer passwords.

---

## My AI Usage

This repository was developed collaboratively with **Antigravity** (AI coding assistant):
- **Backend & Architecture:** Clean Architecture layering, PostgreSQL schema/Alembic migrations, FastAPI routers, domain services, Pytest suite, and documentation were drafted with AI assistance and verified against executed `pytest`/`ruff` outputs.
- **Frontend & Testing:** React 19/TypeScript architecture, 60-30-10 Tailwind v4 UI components, Zustand memory-only JWT auth + refresh synchronization, URL-synced event search, booking confirmation/cancellation, PDF ticket downloads, admin event/media/QR verification console, and the 53-test Vitest + RTL + MSW suite were built incrementally under `Red → Green → Refactor` commits and reviewed directly against executed `tsc`, `eslint`, `vitest --coverage`, `vite build`, and `vite preview` runs.
- **Full-Stack Integration, Performance & Quality Engineering (Parts 5–6):** Live PostgreSQL constraint/locking verification (`refresh_sessions` FK rotation, `SELECT ... FOR UPDATE`, 20-thread storm & AB/BA `40P01`/`55P03` SQLSTATE conflict translation, `O(1)` anti-N+1 query counts, wildcard `ILIKE` escaping, IST calendar-date & `FakeClock` boundaries, `DEV_DB_AUDIT_VIOLATIONS=0` & `TEST_DB_AUDIT_VIOLATIONS=0`), OWASP Top 10 / API Security Top 10 regression coverage (`backend/tests/security/` + Ruff `S` rules), local benchmark & `EXPLAIN (ANALYZE, BUFFERS)` query audit (`scripts/benchmark_local.py`), independent branch coverage enforcement (`scripts/check_coverage.py`), live Playwright desktop/mobile E2E suites (`5/5` Chromium, `2/2` Pixel 5 Mobile customer flow), requirements traceability reconciliation, and **`124 / 124`** backend (`98.02%` stmts, `90.05%` branches) + **`83 / 83`** frontend tests (`>= 90%` all metrics) verified under `Red → Green → Refactor` TDD. Mutation testing (`mutmut` / `Stryker`) and Firefox/WebKit browser binaries were not executed locally.
- **Human Review & Prompt Logs:** Passwords, secrets, JWT/QR signing keys, and credential files are excluded from Git and test reports; `81 / 81` commits carry `Co-authored-by: Antigravity <AI@users.noreply.github.com>` trailers. Currently `prompts/` holds only [`prompts/README.md`](prompts/README.md) — candidate must export and commit session prompt transcripts before final assessment submission.
- **Candidate Personal Reflection *(fill in before submission)*:**
  - *What AI helped accomplish vs. where manual corrections/decisions were required (e.g., whitespace passwords, SQLSTATE `40P01`/`55P03` mapping, chunked `413` middleware handling, `Idempotency-Key` recovery):* `[Candidate notes here]`
  - *How I verified correctness independently (`pytest`, `check_coverage.py`, `vitest`, Playwright, SQL audits) & key architectural trade-offs I can defend:* `[Candidate notes here]`
