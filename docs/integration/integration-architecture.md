# Full-Stack Integration & Authentication Architecture (Part 5, Sections 1–2)

## 1. End-to-End Runtime Topology

- **Browser / React 19 SPA (`http://localhost:5173`)**: Vite + TypeScript + Tailwind CSS v4 + Zustand (`useAuthStore`, `useUiStore`).
- **FastAPI REST Backend (`http://127.0.0.1:8000`)**: Pure-ASGI security headers, request-context ID (`X-Request-ID`), request size limiter, auth rate limiter, CORS middleware, and centralized domain exception handlers.
- **PostgreSQL 17.12 (`127.0.0.1:5432`)**: Isolated `event_booking` (development, role `event_app`) and `event_booking_test` (test, role `event_test`) databases managed via Alembic (`0001`–`0003`) with `scram-sha-256` authentication.

---

## 2. Canonical API & Contract Reconciliation

| Concept | Canonical Contract Implemented | Notes |
| --- | --- | --- |
| User roles | Backend `"user"` \| `"admin"` (mapped cleanly in `UserPublic`) | Public registration enforces `"user"` only (`ConfigDict(extra="forbid")`); admin provisioning uses `python -m scripts.create_admin`. |
| Event timestamp | `event_datetime` (UTC in PostgreSQL, rendered `Asia/Kolkata` IST in React & PDF) | Booking & cancellation eligibility evaluated authoritatively against server UTC clock. |
| Event media reference | `media_id` -> `GET /api/media/events/{media_id}/{variant}` | Publicly cacheable processed WebP variants (`cover` / `thumbnail`); raw uploads are never exposed directly and EXIF is stripped on ingestion. |
| Booking reference | `booking_reference` (`BKG-...`) | Persisted in `bookings` alongside immutable `unit_price`, `total_price`, and `status`. |
| Login encoding | JSON `POST /api/auth/login` (`email`, `password`) | Returns memory-only `access_token` (HS256, 15m) + sets `HttpOnly` opaque refresh cookie. |
| Pagination metadata | `meta: { page, page_size, total_items, total_pages }` | Used consistently across upcoming events, event search, admin events, and `My Bookings`. |
| Error envelope | `{ success: false, error: { code, message, details, request_id } }` | Normalized via `normalizeApiError()` in `frontend/src/utils/errors.ts`. |

---

## 3. Authentication, Authorization & Session Security Flow

1. **Password Hashing & Timing Safety**: Argon2id via `pwdlib`; constant-work dummy verification runs for unknown emails; 15–128 character passwords preserved without silent truncation/trimming.
2. **JWT Access Token + Refresh Rotation**:
   - Access JWTs are stored strictly in Zustand memory (`useAuthStore`)—never in `localStorage` or `sessionStorage`.
   - `apiClient.ts` validates request URL origin against `envConfig.apiOrigin` before attaching `Authorization: Bearer ...` and triggers a single-flight `refreshAccessToken()` (`inFlightRefresh` mutex + `sessionEpoch` race guard) only once on non-auth `401` responses.
   - `AuthService.refresh()` acquires `SELECT ... FOR UPDATE`, inserts and flushes the replacement `RefreshSession` prior to linking `replaced_by_id` on the revoked predecessor, and revokes the entire session family if reuse of a revoked refresh token is detected.
3. **CSRF & Origin Enforcement**: Cookie-bearing endpoints (`/api/auth/refresh`, `/api/auth/logout`) enforce allowed origin checks alongside `CORS_ALLOWED_ORIGINS`.
4. **RBAC & Resource Ownership**:
   - Frontend guards (`ProtectedRoute`, `AdminRoute`, `GuestRoute`) protect navigation UX and sanitize `returnTo` redirects against open redirects.
   - Backend `require_admin` enforces `403` across event CRUD, seat additions, media upload/deletion, and QR ticket verification.
   - Booking reads, cancellations, and ticket PDF downloads (`GET /api/bookings/{id}/ticket`) enforce `booking.user_id == current_user.id` (`404` even for administrators attempting to touch another user's booking).
5. **Post-Commit Isolation**: Email notifications run outside database transaction locks after commit; ticket PDFs render in memory using ReportLab (`qrcode` + `Pillow`) and HMAC-SHA256 tokens validated dynamically against live PostgreSQL booking status.
