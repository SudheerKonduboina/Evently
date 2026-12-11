# Backend Engineering Handover (Stage 6 Complete)

## 1. Implementation Summary
The FastAPI backend is assembled using Clean Architecture (`Routers → Services → Repositories/Infrastructure → PostgreSQL`), typed Pydantic `Settings`, centralized `ApplicationError` translation, pure ASGI middleware, and genuine Red → Green → Refactor commit history with `Co-authored-by` trailers.

## 2. Implemented & Verified vs. Pending Live PostgreSQL
- **Implemented & Verified via 74 Automated Tests + Ruff:**
  - `Settings` validation & secret masking (`app/core/config.py`)
  - Centralized `ApplicationError` hierarchy, standardized `SuccessResponse`/`ErrorResponse` envelopes, safe `RequestValidationError` / `HTTPException` / `500` handlers (`app/exceptions/`, `app/schemas/`)
  - Pure ASGI middleware (`RequestSizeLimitMiddleware`, `RequestContextMiddleware` with `X-Request-ID`, `SecurityHeadersMiddleware`, `CORSMiddleware`, bounded `InMemoryRateLimiter`) and `/api/health/{live,ready}`
  - Auth (`POST /api/auth/register`, `/login`, `GET /me`, `POST /refresh`, `/logout`, `scripts/create_admin.py`) with Argon2id, PyJWT HS256, hashed refresh rotation, and reuse family revocation
  - Events (`POST /api/events`, `GET /api/events`, `GET /api/events/search`, `GET /api/events/{id}`, `PUT /api/events/{id}`, `DELETE /api/events/{id}`, `DELETE /api/events/{id}/image`, `POST /api/events/{id}/add-seats`, `GET /api/admin/events`)
  - Bookings (`POST /api/events/{id}/book`, `GET /api/bookings/me`, `GET /api/bookings/{id}`, `POST /api/bookings/{id}/cancel`) with `Decimal` pricing, historical preservation, `Idempotency-Key`, and owner-only access
  - Tickets (`GET /api/bookings/{id}/ticket`, `POST /api/tickets/verify`) with HMAC-SHA256 QR tokens and on-demand ReportLab A4 PDFs
  - Media (`POST /api/uploads/event-images`, `GET /api/media/events/{media_id}/{cover|thumbnail}`, `scripts/cleanup_orphan_media.py`) with Pillow WebP optimization & EXIF stripping
  - Notifications (`NotificationService`, Jinja2 HTML+TXT templates, `ConsoleEmailSender`, `SmtpEmailSender`, `FakeEmailSender`)
- **Implemented & Pending Live PostgreSQL Execution:**
  - Alembic migrations (`0001_users_sessions`, `0002_media_events`, `0003_bookings_idempotency`), SQLAlchemy PostgreSQL repositories, `scripts/check_database.py`, `scripts/seed_demo_data.py`, and the 2 skipped PostgreSQL integration/concurrency tests (`tests/integration/test_postgres_integration.py`, `tests/concurrency/test_postgres_concurrency.py`) await a local PostgreSQL installation on `localhost:5432`.

## 3. Frontend Integration Contract
- Base URL: `http://localhost:8000` (CORS allows `http://localhost:5173` with credentials).
- Auth flow: Store `access_token` in React memory (Zustand); refresh cookie (`eventpass_refresh_token`, `HttpOnly`, `SameSite=Lax`, `Path=/api/auth`) handles session restoration via `POST /api/auth/refresh`.
- Errors: Always inspect `error.code` and `error.details` per [api-specification.md](../api/api-specification.md).

## 4. Next Milestone
- **Stage 7 — Frontend Development (`frontend/`):** React 19 + Vite + Tailwind CSS + Zustand + React Router + Axios + React Hook Form + Zod + Vitest.
