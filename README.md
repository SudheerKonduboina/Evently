# Evently (EventPass) — Event Ticket Booking System

A full-stack Event Ticket Booking System built with **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, **PostgreSQL**, **React 19**, **TypeScript**, **Tailwind CSS v4**, and **Zustand**, following Clean Architecture, Test-Driven Development (`Red → Green → Refactor`), and strict security/transactional invariants.

> **Current Status:**
> - **Backend (Stage 6):** Complete — `74 passed, 2 skipped` (`pytest`, `88%` combined branch coverage, `ruff` clean); 2 live PostgreSQL integration/concurrency tests await local PostgreSQL.
> - **Frontend (Stage 7):** Complete (`Conditionally Ready` pending live PostgreSQL + FastAPI startup for Playwright E2E) — `12` test files (`53 / 53` Vitest/RTL/MSW tests passing), `95.07%` statements/lines, `85.20%` branches, `91.54%` functions, `0` TypeScript errors, `0` ESLint warnings, Vite production build & preview verified.

---

## Engineering Documentation

- **Stage 1 — Requirements & Traceability:** [requirement-analysis.md](docs/requirements/requirement-analysis.md)
- **Stage 2 & 3 — Domain Model & Clean Architecture:** [system-architecture.md](docs/architecture/system-architecture.md)
- **Stage 4 — PostgreSQL Schema, Constraints & Locking:** [database-design.md](docs/database/database-design.md)
- **Stage 5 — REST API Contract & Error Registry:** [api-specification.md](docs/api/api-specification.md)
- **Stage 6 — Backend Test & Handover Reports:**
  - [backend-test-report.md](docs/testing/backend-test-report.md)
  - [backend-handover.md](docs/architecture/backend-handover.md)
- **Stage 7 — Frontend Architecture, Test Report & Known Limitations:**
  - [frontend-architecture.md](docs/architecture/frontend-architecture.md)
  - [frontend-test-report.md](docs/testing/frontend-test-report.md)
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

## Troubleshooting

- **CORS error on `npm run preview` (`http://localhost:4173`):** Add `"http://localhost:4173"` to `CORS_ALLOWED_ORIGINS` in `backend/.env` and restart FastAPI.
- **Port conflict (`5173` or `8000`):** Ensure no stale dev process holds the port (`vite.config.ts` enforces `strictPort: true` so API origin mismatches fail loudly).
- **Registration password rejected:** Both frontend Zod validation and backend Pydantic enforce a minimum of **15 characters** (max 128) for customer passwords.

---

## My AI Usage

This repository was developed collaboratively with **Antigravity** (AI coding assistant):
- **Backend & Architecture:** Clean Architecture layering, PostgreSQL schema/Alembic migrations, FastAPI routers, domain services, Pytest suite, and documentation were drafted with AI assistance and verified against executed `pytest`/`ruff` outputs.
- **Frontend & Testing:** React 19/TypeScript architecture, 60-30-10 Tailwind v4 UI components, Zustand memory-only JWT auth + refresh synchronization, URL-synced event search, booking confirmation/cancellation, PDF ticket downloads, admin event/media/QR verification console, and the 53-test Vitest + RTL + MSW suite were built incrementally under `Red → Green → Refactor` commits and reviewed directly against executed `tsc`, `eslint`, `vitest --coverage`, `vite build`, and `vite preview` runs.
- **Attribution & Prompt Logs:** AI-assisted commits carry `Co-authored-by: Antigravity <AI@users.noreply.github.com>` trailers; session transcripts belong in [`prompts/`](prompts/README.md).
