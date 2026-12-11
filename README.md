# EventPass — Event Ticket Booking System

A full-stack Event Ticket Booking System built with **FastAPI**, **SQLAlchemy 2.x**, **Alembic**, **PostgreSQL**, **React 19**, **Tailwind CSS**, and **Zustand**, following Clean Architecture, Test-Driven Development (`Red → Green → Refactor`), and strict security/transactional invariants.

> **Current Stage:** Stages 1–5 (Requirement Analysis, Domain Modeling, System Architecture, PostgreSQL Database Design, REST API Contract, and Architecture Decision Records) are complete. Implementation begins in Stage 6 (Backend TDD) once local PostgreSQL is provisioned.

---

## Engineering Documentation

- **Stage 1 — Requirements & Traceability:** [requirement-analysis.md](docs/requirements/requirement-analysis.md)
- **Stage 2 & 3 — Domain Model & Clean Architecture:** [system-architecture.md](docs/architecture/system-architecture.md)
- **Stage 4 — PostgreSQL Schema, Constraints & Locking:** [database-design.md](docs/database/database-design.md)
- **Stage 5 — REST API Contract & Error Registry:** [api-specification.md](docs/api/api-specification.md)
- **Architecture Decision Records (ADRs):**
  - [ADR-001: Password Hashing, JWT & Refresh Sessions](docs/decisions/ADR-001-password-hashing-and-jwt.md)
  - [ADR-002: Event Lifecycle, Soft Deletion & Concurrency Control](docs/decisions/ADR-002-event-and-inventory-concurrency.md)
  - [ADR-003: On-Demand Tickets, Local Media & Post-Commit Emails](docs/decisions/ADR-003-tickets-media-and-notifications.md)
  - [ADR-004: Centralized Exceptions, Logging & Observability](docs/decisions/ADR-004-error-handling-and-observability.md)

---

## Technology Stack

- **Backend:** Python 3.12+ / FastAPI / SQLAlchemy 2.x / Alembic / PostgreSQL / Pydantic v2 / `pwdlib[argon2]` / `PyJWT` / `ReportLab` / `qrcode` / `Pillow` / `Jinja2`
- **Frontend:** React 19 / Vite / Tailwind CSS / Zustand / React Router / Axios / React Hook Form / Zod
- **Quality & Testing:** `pytest` / `pytest-cov` / `httpx` / `ruff` / `vitest` / `playwright`

---

## Prerequisites & Local PostgreSQL Setup (Pending Stage 6)

Before running Stage 6 backend migrations and concurrency tests:

1. Install **PostgreSQL** locally (Windows installer or package manager) and ensure the PostgreSQL service is running on port `5432`.
2. Create isolated development and test databases/roles in `psql`:
   ```sql
   CREATE ROLE event_app LOGIN;
   CREATE DATABASE event_booking OWNER event_app;
   CREATE ROLE event_test LOGIN;
   CREATE DATABASE event_booking_test OWNER event_test;
   \password event_app
   \password event_test
   ```

---

## My AI Usage

This repository is developed collaboratively with **Antigravity** (AI coding assistant). All AI-assisted design documents, code, and tests are reviewed, verified against executed commands/tests, and attributed via `Co-authored-by` trailers in Git commits. Exported AI conversation histories are preserved under [`prompts/`](prompts/README.md).
