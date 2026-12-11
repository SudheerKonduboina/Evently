# EventPass — Event Ticket Booking System

A full-stack Event Ticket Booking System built with **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, **PostgreSQL**, **React 19**, **Tailwind CSS**, and **Zustand**, following Clean Architecture, Test-Driven Development (`Red → Green → Refactor`), and strict security/transactional invariants.

> **Current Stage:** **Stage 6 (Backend Engineering & TDD)** is complete (74 unit/API/security tests passing, Ruff clean, 88% combined branch coverage; 2 PostgreSQL integration/concurrency tests ready and awaiting local PostgreSQL). Proceeding to **Stage 7 (Frontend Development)**.

---

## Engineering Documentation

- **Stage 1 — Requirements & Traceability:** [requirement-analysis.md](docs/requirements/requirement-analysis.md)
- **Stage 2 & 3 — Domain Model & Clean Architecture:** [system-architecture.md](docs/architecture/system-architecture.md)
- **Stage 4 — PostgreSQL Schema, Constraints & Locking:** [database-design.md](docs/database/database-design.md)
- **Stage 5 — REST API Contract & Error Registry:** [api-specification.md](docs/api/api-specification.md)
- **Stage 6 — Backend Test & Handover Reports:**
  - [backend-test-report.md](docs/testing/backend-test-report.md)
  - [backend-handover.md](docs/architecture/backend-handover.md)
- **Architecture Decision Records (ADRs):**
  - [ADR-001: Password Hashing, JWT & Refresh Sessions](docs/decisions/ADR-001-password-hashing-and-jwt.md)
  - [ADR-002: Event Lifecycle, Soft Deletion & Concurrency Control](docs/decisions/ADR-002-event-and-inventory-concurrency.md)
  - [ADR-003: On-Demand Tickets, Local Media & Post-Commit Emails](docs/decisions/ADR-003-tickets-media-and-notifications.md)
  - [ADR-004: Centralized Exceptions, Logging & Observability](docs/decisions/ADR-004-error-handling-and-observability.md)

---

## Backend Local Setup (Windows PowerShell)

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
5. **Run tests & static checks:**
   ```powershell
   .\.venv\Scripts\ruff.exe check .
   .\.venv\Scripts\python.exe -m pytest --cov=app --cov-branch --cov-report=term-missing -v
   ```
   *(Set `$env:TEST_DATABASE_URL="postgresql+psycopg://event_test:<password>@localhost:5432/event_booking_test"` to run live PostgreSQL integration and concurrency tests.)*
6. **Start the FastAPI backend:**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```
   Swagger UI: `http://localhost:8000/docs` · Liveness: `http://localhost:8000/api/health/live` · Readiness: `http://localhost:8000/api/health/ready`

---

## My AI Usage

This repository is developed collaboratively with **Antigravity** (AI coding assistant). All AI-assisted design documents, backend code, and tests are reviewed, verified against executed `pytest`/`ruff` outputs, and attributed via `Co-authored-by` trailers in Git commits. Exported AI conversation histories belong in [`prompts/`](prompts/README.md).
