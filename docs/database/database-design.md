# Stage 4 — PostgreSQL Database Design & Integrity Architecture

---

## 1. Persistence Principles

- **Engine:** PostgreSQL (separate `event_booking` dev and `event_booking_test` test databases; SQLAlchemy 2.x synchronous ORM + `psycopg` v3).
- **Migrations:** Alembic exclusively (`alembic upgrade head`, `alembic check`); `Base.metadata.create_all()` is never used for runtime schema management.
- **Primary Keys:** UUIDv4 across all persistent entities.
- **Timestamps:** Timezone-aware `TIMESTAMPTZ` normalized to UTC (`created_at`, `updated_at` on all primary tables).
- **Monetary Values:** `NUMERIC(12,2)` for unit prices and `NUMERIC(18,2)` for booking totals (`Decimal` in Python; zero floating-point arithmetic).

---

## 2. Entity-Relationship Schema

### 2.1 `users`

| Column | Type | Constraints / Default |
| :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` |
| `name` | `VARCHAR(120)` | `NOT NULL` |
| `email` | `VARCHAR(255)` | `NOT NULL`, `CONSTRAINT uq_users_email UNIQUE` (normalized lowercase) |
| `password_hash` | `TEXT` | `NOT NULL` |
| `role` | `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'user'`, `CONSTRAINT ck_users_role CHECK (role IN ('user', 'admin'))` |
| `is_active` | `BOOLEAN` | `NOT NULL`, `DEFAULT true` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |

### 2.2 `refresh_sessions`

| Column | Type | Constraints / Default |
| :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` |
| `user_id` | `UUID` | `NOT NULL`, `FK -> users.id ON DELETE CASCADE` |
| `token_hash` | `VARCHAR(128)` | `NOT NULL`, `CONSTRAINT uq_refresh_sessions_token_hash UNIQUE` |
| `family_id` | `UUID` | `NOT NULL` |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `revoked_at` | `TIMESTAMPTZ` | `NULL` |
| `replaced_by_id` | `UUID` | `NULL`, `FK -> refresh_sessions.id ON DELETE SET NULL` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

### 2.3 `media_assets`

*(Dedicated table chosen over inline columns on `events` so uploaded images exist before event creation, support orphan-cleanup grace periods, and avoid deleting files still referenced by another update.)*

| Column | Type | Constraints / Default |
| :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` |
| `cover_storage_key` | `VARCHAR(255)` | `NOT NULL`, `CONSTRAINT uq_media_cover_key UNIQUE` |
| `thumbnail_storage_key` | `VARCHAR(255)` | `NOT NULL`, `CONSTRAINT uq_media_thumb_key UNIQUE` |
| `content_type` | `VARCHAR(50)` | `NOT NULL` (`image/webp`) |
| `size_bytes` | `BIGINT` | `NOT NULL`, `CONSTRAINT ck_media_size_positive CHECK (size_bytes > 0)` |
| `width` | `INTEGER` | `NOT NULL`, `CONSTRAINT ck_media_width_positive CHECK (width > 0)` |
| `height` | `INTEGER` | `NOT NULL`, `CONSTRAINT ck_media_height_positive CHECK (height > 0)` |
| `uploaded_by` | `UUID` | `NOT NULL`, `FK -> users.id ON DELETE RESTRICT` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |

### 2.4 `events`

| Column | Type | Constraints / Default |
| :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` |
| `event_code` | `VARCHAR(50)` | `NOT NULL`, `CONSTRAINT uq_events_event_code UNIQUE` (stored trimmed uppercase) |
| `name` | `VARCHAR(150)` | `NOT NULL` |
| `description` | `TEXT` | `NULL` |
| `venue` | `VARCHAR(255)` | `NOT NULL` |
| `category` | `VARCHAR(50)` | `NOT NULL` |
| `event_datetime` | `TIMESTAMPTZ` | `NOT NULL` |
| `ticket_price` | `NUMERIC(12,2)` | `NOT NULL`, `CONSTRAINT ck_events_ticket_price_non_negative CHECK (ticket_price >= 0)` |
| `total_capacity` | `INTEGER` | `NOT NULL`, `CONSTRAINT ck_events_capacity_non_negative CHECK (total_capacity >= 0)` |
| `seats_available` | `INTEGER` | `NOT NULL`, `CONSTRAINT ck_events_available_seats_non_negative CHECK (seats_available >= 0)`, `CONSTRAINT ck_events_available_seats_within_capacity CHECK (seats_available <= total_capacity)` |
| `media_id` | `UUID` | `NULL`, `FK -> media_assets.id ON DELETE SET NULL` |
| `created_by` | `UUID` | `NOT NULL`, `FK -> users.id ON DELETE RESTRICT` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` |

### 2.5 `bookings`

| Column | Type | Constraints / Default |
| :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` |
| `booking_reference` | `VARCHAR(32)` | `NOT NULL`, `CONSTRAINT uq_bookings_reference UNIQUE` |
| `user_id` | `UUID` | `NOT NULL`, `FK -> users.id ON DELETE RESTRICT` |
| `event_id` | `UUID` | `NOT NULL`, `FK -> events.id ON DELETE RESTRICT` |
| `tickets` | `INTEGER` | `NOT NULL`, `CONSTRAINT ck_bookings_tickets_positive CHECK (tickets >= 1)` |
| `unit_price` | `NUMERIC(12,2)` | `NOT NULL`, `CONSTRAINT ck_bookings_unit_price_non_negative CHECK (unit_price >= 0)` |
| `total_price` | `NUMERIC(18,2)` | `NOT NULL`, `CONSTRAINT ck_bookings_total_price_non_negative CHECK (total_price >= 0)`, `CONSTRAINT ck_bookings_total_matches_unit_times_tickets CHECK (total_price = unit_price * tickets)` |
| `currency` | `CHAR(3)` | `NOT NULL`, `DEFAULT 'INR'` |
| `status` | `VARCHAR(20)` | `NOT NULL`, `CONSTRAINT ck_bookings_status CHECK (status IN ('confirmed', 'cancelled'))` |
| `booked_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `cancelled_at` | `TIMESTAMPTZ` | `NULL`, `CONSTRAINT ck_bookings_cancelled_at_consistency CHECK ((status = 'confirmed' AND cancelled_at IS NULL) OR (status = 'cancelled' AND cancelled_at IS NOT NULL))` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` |

### 2.6 `booking_idempotency_keys`

| Column | Type | Constraints / Default |
| :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY` |
| `user_id` | `UUID` | `NOT NULL`, `FK -> users.id ON DELETE CASCADE` |
| `operation` | `VARCHAR(50)` | `NOT NULL` (`create_booking`) |
| `idempotency_key` | `VARCHAR(128)` | `NOT NULL` |
| `request_hash` | `VARCHAR(64)` | `NOT NULL` (SHA-256 of canonical `event_id` + `tickets`) |
| `booking_id` | `UUID` | `NOT NULL`, `FK -> bookings.id ON DELETE CASCADE` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` |
| — | `UNIQUE` | `CONSTRAINT uq_idempotency_scope UNIQUE (user_id, operation, idempotency_key)` |

---

## 3. Indexing Strategy

| Index Name | Table & Columns | Purpose |
| :--- | :--- | :--- |
| `ix_refresh_sessions_family_id` | `refresh_sessions (family_id)` | Fast session-family revocation on token reuse detection |
| `ix_refresh_sessions_user_id` | `refresh_sessions (user_id)` | User session lookup |
| `ix_events_active_datetime` | `events (event_datetime ASC, id ASC) WHERE deleted_at IS NULL` | Partial index for upcoming event listing & deterministic pagination |
| `ix_events_category` | `events (category)` | Category filter queries |
| `ix_events_ticket_price` | `events (ticket_price)` | Price range queries |
| `ix_events_media_id` | `events (media_id)` | Orphan media reference checks |
| `ix_bookings_user_booked_at` | `bookings (user_id, booked_at DESC, id DESC)` | `GET /api/bookings/me` deterministic history |
| `ix_bookings_event_status` | `bookings (event_id, status)` | Active booking count before event soft-delete |

*(Unique indexes on `users.email`, `events.event_code`, `bookings.booking_reference`, `refresh_sessions.token_hash`, and `booking_idempotency_keys` scope are automatically backed by their `UNIQUE` constraints.)*

---

## 4. Concurrency, Locking & Soft-Delete Policy

### 4.1 Row-Level Locking & Lock Order
- **Isolation Level:** PostgreSQL `READ COMMITTED` paired with explicit pessimistic row locks (`SELECT ... FOR UPDATE`).
- **Mandatory Lock Acquisition Order:**
  1. `events` row (`get_for_update(event_id)`)
  2. `bookings` row (`get_for_update(booking_id)`) when cancelling
  3. `booking_idempotency_keys` when applicable
- **Revalidation After Lock:** Once the `events` lock is acquired, services recheck `deleted_at IS NULL`, `now < event_datetime`, `seats_available >= tickets`, and read the authoritative `ticket_price`.
- **Short Transactions:** No SMTP calls, PDF rendering, or Pillow image decoding ever run inside a database transaction holding row locks.

### 4.2 Soft-Delete Policy Rationale
- **`events`:** Uses `deleted_at` soft deletion so historical `bookings` (and customer booking histories) retain valid `event_id` references without cascading deletes. Deletion is blocked (`409 EVENT_HAS_ACTIVE_BOOKINGS`) if any `confirmed` booking exists; `event_code` remains globally unique across active and deleted records to avoid historical code reuse confusion.
- **`bookings`:** Never deleted; cancellations transition `status` from `confirmed` to `cancelled` with `cancelled_at`.
- **`users`:** Uses `is_active = false` deactivation rather than hard deletion when historical bookings exist (`ON DELETE RESTRICT` on `bookings.user_id`).
- **`refresh_sessions` / `booking_idempotency_keys`:** Safe to prune after expiry; not soft-deleted.

---

## 5. Planned Alembic Migration Sequence

1. `0001_create_users_and_refresh_sessions`: `users`, `refresh_sessions`, indexes, constraints.
2. `0002_create_media_and_events`: `media_assets`, `events`, check constraints, partial active index.
3. `0003_create_bookings_and_idempotency`: `bookings`, `booking_idempotency_keys`, monetary/status checks, indexes.
