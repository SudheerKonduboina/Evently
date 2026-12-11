# Evently Performance, Query Plan & Reliability Report (Part 6 — Section 9)

**Execution Date:** 2026-12-11  
**Target Environment:** Local Windows (`win32`), Python `3.12.1`, PostgreSQL `17.12` (`event_booking_test` isolated instance), Uvicorn (`1` worker process on `127.0.0.1:8000`), React 19 + Vite `6.4.6` production build (`vite preview` on `127.0.0.1:4173`), Playwright Chromium (`headless`).  
**Benchmark Script:** [benchmark_local.py](../../backend/scripts/benchmark_local.py) (`current_database() == "event_booking_test"` safety guard; development DB `event_booking` remained untouched).

> [!NOTE]
> **Measurement Scope Disclaimer:** All figures below come directly from two controlled local loopback runs (`Run 1` and `Run 2`) executed on a single Windows workstation rather than a multi-node production cluster. They validate database query index behavior, concurrency correctness under contention, memory/connection stability, and baseline loopback responsiveness, and must not be extrapolated directly into multi-region production capacity guarantees. During HTTP benchmarking, `RATE_LIMIT_ENABLED=false`, `EMAIL_BACKEND=fake`, and an isolated temp `MEDIA_ROOT` were set for the temporary Uvicorn instance so high-rate auth calls and image uploads could be benchmarked cleanly; Argon2id cost and PostgreSQL `SELECT ... FOR UPDATE` row locking remained completely active.

---

## 1. Controlled Benchmark Dataset & Schema Indexing

Each run truncated and re-seeded `event_booking_test` cleanly and ran PostgreSQL `ANALYZE`:

- **Dataset Scale:** `101` users (`100` customers + `1` administrator), `100` upcoming events across `6` categories, and `500` historical confirmed/cancelled bookings (`total_price == unit_price * tickets`, `seats_available == total_capacity - SUM(confirmed tickets)`).
- **Existing Indexes Evaluated:**
  - `users`: `uq_users_email` (`UNIQUE (email)`), PK `users_pkey`
  - `events`: partial index `ix_events_active_datetime` (`(event_datetime, id) WHERE deleted_at IS NULL`), `ix_events_category`, `ix_events_ticket_price`, `ix_events_media_id`, `uq_events_event_code`
  - `bookings`: `ix_bookings_user_booked_at` (`(user_id, booked_at, id)`), `ix_bookings_event_status` (`(event_id, status)`), `uq_bookings_reference`

---

## 2. PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)` Query Plan Audit

| Query Scenario | Top Plan Node | Run 1 Exec (ms) | Run 2 Exec (ms) | Run 2 Plan (ms) | Shared Buffer Hits / Reads | Engineering Assessment |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `upcoming_events_page_1` | `Limit` | `0.040` | `0.023` | `2.521` | `10` hits / `0` reads | Sub-millisecond paginated lookup backed by `ix_events_active_datetime` ordering |
| `filtered_search_category_price_date` | `Limit` | `0.067` | `0.052` | `0.165` | `4` hits / `0` reads | Combined predicate filtering (`category`, `ticket_price`, active future window) |
| `text_ilike_name_search` | `Limit` | `0.159` | `0.112` | `0.162` | `4` hits / `0` reads | Escaped `ILIKE` executes in `~0.11 ms` on active dataset |
| `my_bookings_history` | `Limit` | `0.066` | `0.042` | `1.894` | `7` hits / `0` reads | User-scoped booking ordering via `(user_id, booked_at, id)` |
| `user_login_email_lookup` | `Seq Scan` (`users`) | `0.061` | `0.050` | `2.164` | `3` hits / `0` reads | Planner intentionally chooses `Seq Scan` at `101` rows (`3` heap pages); `uq_users_email` index activates at larger table sizes |
| `booking_event_for_update_lock` | `LockRows` | `0.038` | `0.068` | `0.115` | `5` hits / `0` reads | Direct primary-key lock acquisition with zero table-wide scan |

**Index Decision:** Adding speculative `pg_trgm` GIN indexes was intentionally skipped under YAGNI because `ILIKE` search already completes in `0.112 ms–0.159 ms` with `0` disk reads on the benchmark dataset. No schema bloat or unnecessary index write amplification was introduced.

---

## 3. Local HTTP Endpoint Latency & Throughput (Loopback)

Measured with warm-up requests excluded before timing (`2` warm-ups for reads/writes; `1` warm-up for auth/admin uploads).

### Run 2 Latency Breakdown (Run 1 in parentheses for key metrics)

| Endpoint / Operation | Reqs | Errors | Min (ms) | Median p50 (ms) | P95 (ms) | P99 (ms) | Max (ms) | Mean (ms) | RPS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `GET /api/health/live` | 20 | 0 | 0.95 | **1.14** *(1.76)* | 2.29 | 2.38 | 2.41 | 1.34 | 748.06 |
| `GET /api/health/ready` | 20 | 0 | 1.48 | **1.78** *(3.01)* | 2.99 | 3.58 | 3.73 | 1.95 | 512.06 |
| `POST /api/auth/register` *(Argon2id)* | 5 | 0 | 62.65 | **63.95** *(68.45)* | 64.54 | 64.65 | 64.68 | 63.64 | 15.71 |
| `POST /api/auth/login` *(Argon2id)* | 10 | 0 | 58.43 | **61.59** *(58.95)* | 64.70 | 65.25 | 65.38 | 61.91 | 16.15 |
| `GET /api/events` | 25 | 0 | 3.87 | **4.52** *(4.55)* | 5.84 | 5.85 | 5.86 | 4.75 | 210.29 |
| `GET /api/events/search` *(combined filters)* | 25 | 0 | 4.70 | **5.74** *(5.74)* | 6.90 | 7.25 | 7.33 | 5.71 | 175.18 |
| `GET /api/events/{id}` | 25 | 0 | 3.01 | **4.06** *(3.79)* | 5.42 | 5.56 | 5.57 | 4.11 | 243.56 |
| `POST /api/events/{id}/book` *(FOR UPDATE)* | 15 | 0 | 6.62 | **8.60** *(7.69)* | 10.16 | 10.40 | 10.46 | 8.30 | 120.43 |
| `GET /api/bookings/me` | 20 | 0 | 4.76 | **5.59** *(5.21)* | 6.90 | 8.19 | 8.51 | 5.65 | 176.93 |
| `GET /api/bookings/{id}/ticket` *(PDF+QR)* | 15 | 0 | 33.54 | **35.29** *(34.51)* | 39.72 | 42.41 | 43.08 | 35.71 | 28.01 |
| `POST /api/tickets/verify` | 15 | 0 | 4.44 | **4.97** *(5.36)* | 6.24 | 6.43 | 6.48 | 5.25 | 190.45 |
| `POST /api/bookings/{id}/cancel` | 10 | 0 | 13.08 | **14.18** *(15.51)* | 15.90 | 16.61 | 16.79 | 14.35 | 69.68 |
| `POST /api/events` *(Admin)* | 10 | 0 | 4.28 | **5.13** *(4.89)* | 6.25 | 6.46 | 6.52 | 5.19 | 192.58 |
| `POST /api/uploads/event-images` *(Admin PNG)* | 8 | 0 | 32.59 | **34.17** *(35.04)* | 35.33 | 35.40 | 35.41 | 34.22 | 29.23 |

- **Observation:** Authentication latency (~58–68 ms) reflects deliberate `Argon2id` password hashing work per OWASP recommendations and was intentionally preserved unchanged. Read endpoints average `4.0–5.8 ms`, atomic PostgreSQL booking executes in `~8 ms` median, and on-demand ReportLab/Pillow rendering completes in `~34–35 ms`.

---

## 4. Controlled Load, Hot-Event Contention & Memory/Pool Stability

| Test Scenario | Run 1 Measured Result | Run 2 Measured Result | Invariants Verified |
| :--- | :--- | :--- | :--- |
| **Mixed 15-Worker Workload** (`90` mixed HTTP ops: list, search, book, history, PDF) | `90/90` OK, `0` unexpected errors, wall `1.818s`, p50 `99.39 ms`, p95 `188.25 ms`, max `240.27 ms`, `49.51 RPS` | `90/90` OK, `0` unexpected errors, wall `1.852s`, p50 `101.11 ms`, p95 `200.25 ms`, max `281.80 ms`, `48.58 RPS` | `0` failed reads/bookings under 15-thread concurrency |
| **Hot-Event Contention Storm** (`10` seats, `20` barrier-synchronized HTTP threads) | `10` HTTP `201`, `10` HTTP `409`, `0` unexpected, `final_seats=0`, wall `1.605s`, p50 `151.45 ms`, max `195.46 ms` | `10` HTTP `201`, `10` HTTP `409`, `0` unexpected, `final_seats=0`, wall `1.511s`, p50 `151.52 ms`, max `169.63 ms` | Zero overselling; exact 10/10 seat conservation |
| **Memory & Connection Pool Check** (`30` sequential create -> PDF render -> cancel cycles) | Cold measurement (included 1st-run ReportLab TTF cache init): `6284.33 KiB` delta, `9457.88 KiB` peak, `pool_checked_out_after = 0` | Post-warmup steady measurement (`1` warmup cycle before snapshot): **`57.12 KiB`** net delta (`~1.9 KiB`/cycle), **`3750.43 KiB`** peak, **`pool_checked_out_after = 0`** | Zero leaked SQLAlchemy connections; bounded steady-state allocation |
| **Post-Load DB Audit** (`event_booking_test` & `event_booking`) | `total_violations = 0` (`seat_mismatch=0`, `price_mismatch=0`, `invalid_seats=0`) | `TEST_DB_AUDIT_VIOLATIONS = 0`, `DEV_DB_AUDIT_VIOLATIONS = 0` | Referential & financial invariants held end-to-end |

---

## 5. Frontend Bundle Sizing, Vite Preview Performance & Responsive Check

- **Production Build (`npm run build` / Vite `6.4.6`):** `1738` modules transformed in `5.59s`.
  - Main shell chunk `dist/assets/index-*.js`: `419.77 kB` raw (`135.02 kB` gzip)
  - Tailwind stylesheet `dist/assets/index-*.css`: `35.16 kB` raw (`7.19 kB` gzip)
  - Route-split lazy page chunks (`React.lazy`): `EventsDiscoveryPage` (`13.06 kB` / `4.41 kB` gzip), `MyBookingsPage` (`8.93 kB` / `3.13 kB` gzip), `AdminEventsPage` (`8.72 kB` / `3.04 kB` gzip), `AdminEventFormPage` (`8.68 kB` / `3.46 kB` gzip), `BookEventDialog` (`6.84 kB` / `2.50 kB` gzip), `EventDetailsPage` (`6.05 kB` / `2.26 kB` gzip), `AdminDashboardPage` (`4.63 kB` / `1.51 kB` gzip), `BookingDetailsPage` (`3.63 kB` / `1.31 kB` gzip), `AdminVerifyTicketPage` (`3.49 kB` / `1.48 kB` gzip).
- **Live Vite Production Preview (`vite preview --host 127.0.0.1 --port 4173` on `/login`, Playwright Chromium):**
  - `DOMContentLoaded`: **`61.1 ms`** | `loadEventEnd`: **`62.5 ms`** | First Contentful Paint (`FCP`): **`92.0 ms`**
  - Accessibility landmarks verified: `hasH1 = true`, `hasMain = true`, `hasLabelFor = true`, `pageErrorCount = 0` *(single browser console entry is expected HTTP `401` on initial unauthenticated `POST /api/auth/refresh` bootstrap before login)*
  - Viewport overflow (`scrollWidth - innerWidth`): **`0 px`** at `1440×900` Desktop and **`0 px`** (`375 / 375`) at `375×812` Mobile.
