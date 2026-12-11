# REST API Reference & OpenAPI Specification (Part 7 — Section 3)

**API Base URL (Local):** `http://localhost:8000/api`  
**Interactive Docs (Swagger UI):** `http://localhost:8000/docs` · **ReDoc:** `http://localhost:8000/redoc`  
**Exported OpenAPI Schema (`3.1.0`):** [openapi.json](./openapi.json) *(generated from `create_app()` covering `21` paths / `24` HTTP operations)*

---

## 0. Interactive Swagger Authorization Guide

1. Start PostgreSQL and FastAPI (`uvicorn app.main:app --reload` inside `backend/`), then open `http://localhost:8000/docs`.
2. Expand **`POST /api/auth/register`** (to create a standard `user`) or **`POST /api/auth/login`** (for a customer or provisioned administrator) and submit your credentials (`min_length=15` password policy for registration).
3. Copy `data.access_token` from the JSON response.
4. Click **Authorize** (`HTTPBearer` / JWT Bearer scheme) in Swagger UI, paste the raw access token, and submit.
5. Execute protected customer or administrator endpoints directly inside Swagger UI (`Authorization: Bearer <token>` is sent automatically). Note that browser refresh-cookie rotation (`POST /api/auth/refresh`, `Path=/api/auth`, `HttpOnly`, `SameSite=Lax`) also enforces `Origin`/`Referer` matching against `CORS_ALLOWED_ORIGINS`.

*(Important: Swagger UI examples never embed real tokens, secrets, or seeded admin passwords. OpenAPI `HTTPBearer` declares authentication metadata, while FastAPI dependencies enforce JWT verification, RBAC roles, and booking ownership on every request.)*

---

## 1. Response Envelopes

### 1.1 Standard Success Envelope
```json
{
  "success": true,
  "message": "Optional human-readable outcome",
  "data": {},
  "meta": {
    "page": 1,
    "page_size": 12,
    "total_items": 1,
    "total_pages": 1
  }
}
```
*(Exceptions: `GET /api/bookings/{id}/ticket` returns `application/pdf`, `GET /api/media/events/{media_id}/{variant}` returns `image/webp`, and `204 No Content` returns no body.)*

### 1.2 Standard Error Envelope
```json
{
  "success": false,
  "error": {
    "code": "INSUFFICIENT_SEATS",
    "message": "Only 3 tickets are currently available.",
    "details": [
      {
        "field": "tickets",
        "message": "Requested tickets exceed available seats.",
        "code": "INSUFFICIENT_SEATS"
      }
    ],
    "request_id": "f3edba16-9b64-43b4-9957-dbf594d645e7"
  }
}
```

---

## 2. Complete Endpoint Matrix

| Method | Endpoint | Access | Success Status | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Guest | `201` | Register standard `user` account |
| `POST` | `/api/auth/login` | Guest | `200` | Authenticate, issue JWT + HttpOnly refresh cookie |
| `GET` | `/api/auth/me` | Authenticated | `200` | Retrieve current user profile |
| `POST` | `/api/auth/refresh` | Refresh Cookie | `200` | Rotate refresh token & issue new access JWT |
| `POST` | `/api/auth/logout` | Authenticated / Cookie | `200` | Revoke active refresh session & clear cookie |
| `POST` | `/api/events` | Admin | `201` | Create event with unique normalized `event_code` |
| `GET` | `/api/events` | Authenticated | `200` | Paginated upcoming non-deleted events (includes sold out) |
| `GET` | `/api/events/search` | Authenticated | `200` | Combined DB-level search & filter (registered before `/{id}`) |
| `GET` | `/api/events/{id}` | Authenticated | `200` | Event details & backend-computed `status` / `is_bookable` |
| `PUT` | `/api/events/{id}` | Admin | `200` | Full metadata replacement (does not overwrite inventory) |
| `DELETE` | `/api/events/{id}` | Admin | `204` | Soft-delete event if zero confirmed bookings (`409` otherwise) |
| `POST` | `/api/events/{id}/add-seats` | Admin | `200` | Atomically increment `total_capacity` and `seats_available` |
| `DELETE` | `/api/events/{id}/image` | Admin | `200` | Remove event cover image association |
| `GET` | `/api/admin/events` | Admin | `200` | Admin listing including past, sold-out, and upcoming events |
| `POST` | `/api/events/{id}/book` | Authenticated | `201` | Atomically reserve seats & create booking (`Idempotency-Key` optional) |
| `GET` | `/api/bookings/me` | Authenticated | `200` | Paginated booking history for authenticated user |
| `GET` | `/api/bookings/{id}` | Booking Owner | `200` | Booking details (`404` if missing or owned by another user) |
| `POST` | `/api/bookings/{id}/cancel` | Booking Owner | `200` | Atomically cancel booking & restore seats prior to start |
| `GET` | `/api/bookings/{id}/ticket` | Booking Owner | `200` | On-demand confirmed ticket PDF (`application/pdf`) |
| `POST` | `/api/tickets/verify` | Admin | `200` | Verify signed QR token against authoritative PostgreSQL booking |
| `POST` | `/api/uploads/event-images` | Admin | `201` | Upload, decode, sanitize, and store WebP cover + thumbnail |
| `GET` | `/api/media/events/{media_id}/{variant}` | Public (published) / Admin | `200` | Serve `cover` or `thumbnail` WebP (`X-Content-Type-Options: nosniff`) |
| `GET` | `/api/health/live` | Public | `200` | Process liveness probe |
| `GET` | `/api/health/ready` | Public | `200` / `503` | Database readiness probe (`SELECT 1` with bounded timeout) |

---

## 3. Validation & Business Contract Highlights

### 3.1 Authentication (`/api/auth/*`)
- `POST /api/auth/register`: `extra="forbid"`. Validates `name` (1–120 chars), `email` (RFC format, normalized strip+lowercase), `password` (15–128 chars). Assigns `role="user"` unconditionally.
- `POST /api/auth/login`: Rate-limited (5 failures/min per account+IP). Generic `401 INVALID_CREDENTIALS` for bad email, bad password, or inactive account; executes dummy Argon2id verify for nonexistent users.
- `POST /api/auth/refresh`: Validates `Origin` header against `FRONTEND_ORIGIN` + `SameSite=Lax` HttpOnly cookie (`Path=/api/auth`). Rotates token atomically; reuse of a revoked token revokes the entire `family_id`.

### 3.2 Events (`/api/events/*`)
- **Categories:** `concert`, `conference`, `sports`, `theatre`, `workshop`, `technology`, `education`, `business`, `festival`, `entertainment`, `other` (case-normalized lowercase on backend).
- **Create (`POST /api/events`):** Rejects past `event_datetime`, naive datetimes without timezone, `ticket_price < 0`, `seats_available < 0`, non-int/boolean `seats_available`, or nonexistent `media_id`. Sets `total_capacity = seats_available`.
- **Search (`GET /api/events/search`):** Query params: `name`, `venue`, `category`, `date_from`, `date_to`, `min_price`, `max_price`, `page` (default `1`), `page_size` (default `12`, max `100`), `sort_by` (`event_datetime`, `ticket_price`, `name`, `created_at`, `seats_available`), `sort_order` (`asc`, `desc`). Date-only `date_to` translates to `< (date_to + 1 day)` in `APP_TIMEZONE` converted to UTC.
- **Update (`PUT /api/events/{id}`):** Full replacement of mutable metadata (`event_code`, `name`, `description`, `venue`, `category`, `event_datetime`, `ticket_price`, `media_id`). Never alters `total_capacity` or `seats_available`; rejects moving an event with confirmed bookings into the past.
- **Add Seats (`POST /api/events/{id}/add-seats`):** `{ "seats": int }` with `strict=True, ge=1`, `extra="forbid"`.

### 3.3 Bookings & Tickets (`/api/bookings/*`, `/api/tickets/*`)
- **Book (`POST /api/events/{id}/book`):** `{ "tickets": int }` (`strict=True, ge=1`, `extra="forbid"`). Optional `Idempotency-Key` header. Rejects `now >= event_datetime` (`409 EVENT_ALREADY_STARTED`) and `tickets > seats_available` (`409 INSUFFICIENT_SEATS`).
- **Cancel (`POST /api/bookings/{id}/cancel`):** Owner-only (returns `404 BOOKING_NOT_FOUND` for other users including admins). Rejects `now >= event_datetime` (`409 CANCELLATION_NOT_ALLOWED`) and already-cancelled (`409 BOOKING_ALREADY_CANCELLED`).
- **Ticket PDF (`GET /api/bookings/{id}/ticket`):** Owner-only; rejects cancelled bookings (`409 TICKET_NOT_AVAILABLE`); sets `Cache-Control: private, no-store`, `Content-Disposition: attachment; filename="ticket-<REF>.pdf"`, `X-Content-Type-Options: nosniff`.
- **Verify QR (`POST /api/tickets/verify`):** Admin-only; body `{ "token": "..." }`. Returns `200` with `is_valid: true/false` and `verification_status` (`confirmed`, `cancelled`, `invalid_signature`, `invalid_token`, `not_found`, `event_unavailable`).

---

## 4. Authoritative Error Code Registry

| Error Code | HTTP Status | Trigger |
| :--- | :--- | :--- |
| `BAD_REQUEST` | `400` | Malformed JSON or unsupported request |
| `AUTHENTICATION_REQUIRED` | `401` | Missing Bearer token or refresh cookie |
| `INVALID_CREDENTIALS` | `401` | Wrong email/password or inactive login |
| `TOKEN_EXPIRED` | `401` | Expired access JWT or refresh session |
| `INVALID_TOKEN` | `401` | Tampered/malformed JWT or token reuse |
| `FORBIDDEN` | `403` | Insufficient RBAC role or CSRF origin mismatch |
| `EVENT_NOT_FOUND` | `404` | Event missing or soft-deleted |
| `BOOKING_NOT_FOUND` | `404` | Booking missing or owned by another user |
| `MEDIA_NOT_FOUND` | `404` | Media asset missing or inaccessible |
| `EMAIL_ALREADY_EXISTS` | `409` | Duplicate normalized email on registration |
| `EVENT_CODE_ALREADY_EXISTS` | `409` | Duplicate normalized `event_code` |
| `INSUFFICIENT_SEATS` | `409` | Requested `tickets > seats_available` |
| `EVENT_ALREADY_STARTED` | `409` | Booking attempted at/after `event_datetime` |
| `BOOKING_ALREADY_CANCELLED` | `409` | Double cancellation attempt |
| `CANCELLATION_NOT_ALLOWED` | `409` | Cancellation attempted at/after `event_datetime` |
| `EVENT_HAS_ACTIVE_BOOKINGS` | `409` | Delete event blocked by confirmed bookings |
| `TICKET_NOT_AVAILABLE` | `409` | Ticket download requested for cancelled booking |
| `IDEMPOTENCY_CONFLICT` | `409` | Same `Idempotency-Key` reused with different payload |
| `CONCURRENCY_CONFLICT` | `409` | PostgreSQL serialization/deadlock/lock-timeout (`40001`/`40P01`/`55P03`) after transaction rollback |
| `METHOD_NOT_ALLOWED` | `405` | Unsupported HTTP method on a registered route |
| `FILE_TOO_LARGE` | `413` | Upload/request exceeds byte limit (`Content-Length` or streaming body guard) |
| `UNSUPPORTED_IMAGE_FORMAT` | `415` | Non-JPEG/PNG/WebP image or SVG/GIF |
| `REQUEST_VALIDATION_FAILED` | `422` | Schema, strict-integer, date range, price range, or image dimension error |
| `RATE_LIMIT_EXCEEDED` | `429` | Rate limit reached (includes `Retry-After`) |
| `TICKET_GENERATION_FAILED` | `500` | PDF rendering failure |
| `MEDIA_STORAGE_FAILED` | `500` | Local storage write failure |
| `INTERNAL_SERVER_ERROR` | `500` | Unhandled server exception |
| `DATABASE_UNAVAILABLE` | `503` | PostgreSQL connection/health outage |
| `SERVICE_UNAVAILABLE` | `503` | Database readiness probe failed (`/api/health/ready`) |

---

## 5. Executable JSON Contract Examples & Edge Cases

*(All identifiers, emails, and tokens below are synthetic illustrative examples matching `app/modules/*/schemas.py`.)*

### 5.1 Register & Login (`POST /api/auth/register`, `POST /api/auth/login`)

**Register Request (`201 Created`):**
```json
{
  "name": "Demo Customer",
  "email": "customer@example.com",
  "password": "ExampleOnlyPassword!2026"
}
```
- Submitting `"role": "admin"` is rejected with **`422 REQUEST_VALIDATION_FAILED`** (`extra="forbid"`).
- Passwords `< 15` characters, `> 128` characters, or entirely whitespace are rejected (`422`).

**Login Response (`200 OK` + sets `HttpOnly` `eventpass_refresh_token` cookie):**
```json
{
  "success": true,
  "message": "Authenticated successfully.",
  "data": {
    "access_token": "<example-jwt-access-token>",
    "token_type": "bearer",
    "expires_in": 900,
    "user": {
      "id": "2c8d8f5c-3d44-4b5a-9b7a-111111111111",
      "name": "Demo Customer",
      "email": "customer@example.com",
      "role": "user"
    }
  }
}
```

### 5.2 Event Creation, Seat Addition & Multi-Filter Search (Administrator & Customer)

**Create Event (`POST /api/events` — Admin only, `201 Created`):**
```json
{
  "event_code": "EVT-TECH-001",
  "name": "AI Engineering Summit",
  "description": "Hands-on distributed systems and Python engineering workshop.",
  "venue": "Bengaluru Convention Centre",
  "category": "conference",
  "event_datetime": "2030-06-15T18:30:00+05:30",
  "ticket_price": "499.99",
  "seats_available": 100
}
```

**Combined Search (`GET /api/events/search` — Authenticated, `200 OK`):**
```http
GET /api/events/search?name=Summit&venue=Bengaluru&category=conference&date_from=2030-06-01&date_to=2030-06-30&min_price=100&max_price=1000&sort_by=event_datetime&sort_order=asc&page=1&page_size=12
Authorization: Bearer <access-token>
```
- Filters combine with logical **`AND`**. `name` and `venue` escape `%`, `_`, and `\` before `ILIKE`. Date-only `date_from`/`date_to` convert `Asia/Kolkata` calendar boundaries to `[start_utc, end_next_day_utc)`. Returns `data: []` (`200`) on zero matches; `422` if `min_price > max_price` or `date_from > date_to`.

**Add Seats (`POST /api/events/{id}/add-seats` — Admin only, `200 OK`):**
```json
{
  "seats": 50
}
```
Response `data`: `{"event_id": "...", "seats_added": 50, "total_capacity": 150, "seats_available": 150}`.

### 5.3 Ticket Booking, Strict Integer Validation & Owner Cancellation

**Book Tickets (`POST /api/events/{id}/book` — Optional `Idempotency-Key` header, `201 Created`):**
```json
{
  "tickets": 3
}
```
- Strict validation (`StrictInt`, `ge=1`, `extra="forbid"`): `0`, `-1`, `1.5`, `true`, `"2"`, `null`, `{}` and client-supplied `"total_price"` or `"user_id"` all fail with **`422 REQUEST_VALIDATION_FAILED`** and leave seats unchanged.
- Response `data` includes server-computed `booking_reference`, `unit_price: "499.99"`, `total_price: "1499.97"`, `currency: "INR"`, `status: "confirmed"`, `booked_at`, `can_cancel`, `can_download_ticket`, and `ticket_download_url`.

**Cancel Booking (`POST /api/bookings/{id}/cancel` — Owner only, empty body, `200 OK`):**
```json
{
  "success": true,
  "message": "Booking cancelled successfully.",
  "data": {
    "id": "5c14f3d9-6c44-4a2b-8f2a-222222222222",
    "booking_reference": "BKG-ABCD123456",
    "status": "cancelled",
    "tickets_restored": 3,
    "cancelled_at": "2030-06-02T10:00:00Z",
    "can_cancel": false,
    "can_download_ticket": false
  }
}
```
- Another user (or an administrator who does not own the booking) receives `404 BOOKING_NOT_FOUND` to avoid leaking existence of private booking UUIDs. Double cancellations return `409 BOOKING_ALREADY_CANCELLED`.

### 5.4 Contract Reconciliation Summary (`Frontend <-> Backend`)
Frontend TypeScript types and Axios service calls (`frontend/src/features/*/services/`, `frontend/src/services/apiClient.ts`) strictly mirror the canonical schema (`event_datetime`, `media_id`, stringified `Decimal` prices, `total_items`, `page_size`, `AuthTokenPayload`, and nested `error.code` envelopes), verified both via OpenAPI schema assertions (`tests/api/test_openapi_and_contracts.py`) and end-to-end PostgreSQL tests (`tests/api/test_api_postgres_e2e.py`).
