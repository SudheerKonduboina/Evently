# Full-Stack Integration Test Report (Part 5, Sections 1–7)

**Execution Date:** 2026-12-11  
**Code Baseline Tested Against:** `0b7c626` (`fcb5720` backend supporting fixes + `0b7c626` frontend resilience & supporting UI fixes + live Playwright & DB verification)  
**Classification:** **READY FOR FINAL ASSESSMENT REVIEW** *(Local Full-Stack)*

---

## 1. Tested Environment & Versions

- **Operating System:** Windows (`win32`)
- **PostgreSQL:** `17.12` running locally on `127.0.0.1:5432` (`UTF8`, `scram-sha-256`)
  - Development DB: `event_booking` (role `event_app`, seeded via `scripts.create_admin` + `scripts.seed_demo_data`)
  - Test DB: `event_booking_test` (role `event_test`, migrated via Alembic `0001`–`0003` `head`)
- **Backend Stack:** Python `3.12.1`, FastAPI `0.167.0`, SQLAlchemy `2.0.59`, Alembic `1.20.1`, Pydantic `2.14.4`, `psycopg` `3.3.10`, PyJWT `2.15.1`, `pwdlib` `0.4.2`, ReportLab `4.5.1`, Pillow `11.3.0`, Pytest `8.4.2`
- **Frontend Stack:** React `19.1.0`, TypeScript `5.8.3`, Vite `6.4.6`, Zustand `5.0.3`, Axios `1.8.4`, Tailwind CSS `4.1.3`, Vitest `3.2.7`, Playwright `1.51.1`, `@axe-core/playwright` `4.10.1`

---

## 2. Executed Quality Gates & Measured Results

### Backend (`backend/`)
- **Lint (`ruff check .`):** Passed (`All checks passed!`)
- **Formatting (`ruff format --check .`):** Passed (`128 files already formatted`)
- **Database Check (`python -m scripts.check_database`):** `Database check OK: PostgreSQL is reachable.`
- **Orphan Media CLI (`python -m scripts.cleanup_orphan_media`):** `[DRY-RUN] Inspected=12, DeletedFiles=0, SkippedRecent=12`
- **Full Pytest Suite with Live PostgreSQL (`pytest --cov=app --cov-branch --cov-fail-under=90 -v`):**
  - **Collected / Executed:** `89` tests (`6` live PostgreSQL integration tests, `5` barrier-synchronized PostgreSQL concurrency tests, `22` FastAPI API/middleware tests, `56` unit tests)
  - **Passed:** `89` | **Failed:** `0` | **Skipped:** `0` (`43.42s`)
  - **Combined Statement + Branch Coverage:** **`92.33%`** (`2600` statements / `139` missed; `400` branches / `79` partial; `app/modules/bookings/service.py` at **`91%`**, `app/modules/events/repository.py` at **`96%`**, `app/modules/tickets/service.py` at **`93%`**)
  - **Live Development Database Inventory Consistency Audit (`event_booking`):** `DEV_DB_AUDIT_VIOLATIONS=0` (`events.total_capacity == events.seats_available + SUM(confirmed bookings.tickets)` verified across all seeded/live events)
  - **PostgreSQL Query Plan Diagnostic (`EXPLAIN (ANALYZE, BUFFERS)` on live `events` table):**
    - `Index Scan using ix_events_active_datetime on events (cost=0.14..8.16 rows=1 width=342) (actual time=0.013..0.014 rows=5 loops=1)`
    - `Buffers: shared hit=2 | Planning Time: 3.877 ms | Execution Time: 0.037 ms`
  - **Notable PostgreSQL Checks Passed:**
    - `test_alembic_migrations_and_postgresql_constraints_and_rollback`
    - `test_refresh_token_rotation_persists_linked_replacement_in_postgres`
    - `test_inventory_lifecycle_historical_pricing_search_and_soft_delete_in_postgres` (100 seats → -3 → -5 → +20 → ₹1,000 → ₹1,500 price bump preserving old totals → cancel 3 = 115 available / 120 capacity)
    - `test_auth_lifecycle_inactive_deactivation_and_role_integrity_in_postgres`
    - `test_search_wildcard_escaping_and_ist_boundaries_in_postgres` (literal `%`/`_` escaping in `ILIKE`, `Asia/Kolkata` calendar-date boundaries)
    - `test_concurrent_bookings_and_cancellations_preserve_inventory_invariant` (`SELECT ... FOR UPDATE` barrier contention)
    - `test_concurrent_add_seats_and_booking_preserve_inventory_in_postgres` (10 + 5 - 4 = 11 with zero lost updates)
    - `test_concurrent_duplicate_registration_persists_single_user_in_postgres`
    - `test_concurrent_duplicate_event_code_add_seats_and_delete_vs_booking_in_postgres` (duplicate code `uq_events_event_code`, dual `add-seats` 100 → 150, atomic `delete_event` vs `create_booking` race)
    - `test_high_concurrency_20_bookings_for_10_seats_and_cancel_vs_new_booking_in_postgres` (20 barrier-synchronized PostgreSQL threads competing for 10 seats → exact 10/10 exhaustion with 0 overbooking, plus simultaneous `cancel_booking` vs `create_booking` contention on 0 seats)
    - `test_started_event_boundaries_and_sql_inventory_consistency_audit_in_postgres` (`FakeClock` advancing to exact `event_datetime` rejects both booking and cancellation cleanly; live SQL consistency audit returns zero mismatches)

### Frontend Static, Unit/Component & Production Build (`frontend/`)
- **TypeScript (`npm run typecheck`):** Passed (`0` errors)
- **ESLint (`npm run lint`):** Passed (`0` errors, `0` warnings)
- **Vitest + React Testing Library + MSW (`npm run test:coverage`):**
  - **Test Files:** `12 passed (12)`
  - **Tests:** `62 passed (62)` | **Failed:** `0` | **Skipped:** `0`
  - **Coverage (`v8`):** **`95.45%`** statements, **`85.68%`** branches, **`92.85%`** functions, **`95.45%`** lines
- **Production Build (`npm run build`):** `tsc -b && vite build` succeeded cleanly (`✓ built in 11.51s`)

### Live End-to-End Playwright Suites (`frontend/e2e/evently.spec.ts` against running PostgreSQL + FastAPI + Vite)
- **Desktop Chromium (`npx playwright test --project=chromium`):** **`3 passed (49.7s)`**
  1. Guest redirect to `/login` + `@axe-core/playwright` WCAG 2.2 AA scan (`0` violations)
  2. Customer lifecycle: register → login → upcoming events → combined URL search filters (`name`, `venue`, `category`, `min_price`, `max_price`, sort) + reload persistence → atomic booking → binary `.pdf` download → `/bookings` verification → `/admin` `403` Forbidden guard → cancellation & seat restoration → sign out & post-logout protected-route redirect (`/login?returnTo=%2Fbookings`)
  3. Dual-context Admin, Media, QR, Inventory Recovery & Security Isolation lifecycle:
     - Admin login + `/admin` WCAG scan (`0` violations)
     - Multipart PNG upload → WebP cover rendered cleanly in customer catalog (`naturalWidth > 0`)
     - Duplicate `event_code` `409` rejection + `add-seats` (+20)
     - Customer `3`-ticket booking + genuine PDF parsing via `pypdf`
     - Price adjustment (`₹1,000` → `₹1,500`) preserving historical booking total (`₹3,000.00`)
     - Active-booking delete block (`409`) vs clean soft-delete on zero-booking event
     - Signed QR verification at `/admin/verify` (rejects tampered tokens, accepts confirmed booking token, immediately rejects after cancellation)
     - Registration role-injection rejection (`POST /api/auth/register` with `role: "admin"` → `422`)
     - Customer B isolation: empty `/bookings`, `/bookings/{otherId}` unavailable UI, direct API `POST /cancel` → `404`, `GET /ticket` → `404`, `POST /events` → `403`
     - Sold-out recovery: `2`-seat event booked to `0/2` (`Booking unavailable` / `Sold out` disabled) → admin adds `3` seats → customer re-books `1` ticket (`2/5`) → clean cancellations and soft-delete teardown
- **Mobile Chrome (`npx playwright test --project=mobile-chrome --grep "Live Customer"`, Pixel 5 viewport):** **`2 passed (15.7s)`**
- **Cross-Browser Note:** Desktop **Firefox** and **WebKit** Playwright binaries are not installed in this local environment (`NOT EXECUTED`).
- **Responsive Viewport Matrix (`capture_evidence.mjs` across live `/events`):** Zero horizontal overflow (`scrollWidth <= innerWidth + 1`) confirmed at `320px`, `375px`, `768px`, `1024px`, `1440px`, and `1920px`.

### Measured Local Performance & Dependency Audit
- **Measured Live API Baseline (Windows local PostgreSQL 17.12 + FastAPI Uvicorn, 5 seeded events):**
  - `GET /api/events`: **`24.13 ms`**
  - `GET /api/bookings/{id}/ticket` (on-demand ReportLab A4 PDF + QR generation with Unicode TTF font): **`227.24 ms`** (**`55,359 bytes`**)
  - `POST /api/tickets/verify`: **`21.59 ms`**
- **Frontend Dependency Audit (`npm audit --audit-level=moderate`):** `8` total advisories (`vitest`/`@vitest/mocker`/`glob`/`minimatch`/`tinypool` dev-only, plus runtime `zod <4.6.6` high); fixes require breaking major upgrades (`vitest@5.1.2`, `zod@4.6.7`) and remain deferred without forcing incompatible upgrades.

---

## 3. Defects Discovered & Fixed via TDD During Integration

| Defect | Root Cause | Regression Test & Fix Commits |
| --- | --- | --- |
| Live PostgreSQL `SET LOCAL statement_timeout` parameter failure | PostgreSQL rejects `$1` bind parameter directly inside `SET LOCAL` | Fixed with `SELECT set_config('statement_timeout', :ms, true)` (`576753d`, `0473ab4`) |
| `SELECT ... FOR UPDATE` stale identity-map seats inside session | SQLAlchemy identity map cached old row values on re-read | Fixed via `.execution_options(populate_existing=True)` (`576753d`) |
| `EventDetailsPage` booking dialog unmounted on post-booking refresh | `loadEvent()` set `isLoading = true`, unmounting `<BookEventDialog />` while reloading seats | Red (`86a67ec`) → Green `loadEvent({ silent: true })` (`6f49b45`) |
| `POST /api/auth/refresh` `500 ForeignKeyViolation` in PostgreSQL | `existing.replaced_by_id` flushed before inserting child `RefreshSession` | Red (`3971e12`) → Green `uow.flush()` after `add(replacement)` (`46062a9`) |
| Unhandled `SyntaxError` on corrupted PNG CRC in `PillowImageProcessor` | `Pillow.verify()` raises `SyntaxError` instead of `OSError` on corrupt PNG `IDAT` CRC | Red (`2e28afd`) → Green catching `(OSError, SyntaxError, ValueError)` (`9accaa7`) |
| Bearer token leaked on non-backend absolute URLs in `apiClient` | Request interceptor attached `Authorization` before checking origin | Red (`8d38b1c`) → Green `isApprovedBackendUrl()` guard (`e757197`) |
| Non-dismissing bottom-right toasts blocking form/modal actions on desktop & mobile | Fixed `bottom-4 right-4` container without auto-dismiss overlapped right-hand submit/download controls and stacked on mobile | Non-blocking `pointer-events-none` wrapper, responsive top-mobile/bottom-left-desktop placement, auto-dismiss (`21aa778`, `23f27ff`) |
| `BookEventDialog` rotated `Idempotency-Key` on network timeout / `5xx` ambiguity | Regenerating `idempotencyKey` on every retry risked duplicate bookings after uncertain transport failures | Preserved `idempotencyKey` across `status === 0` or `status >= 500` retries, rotated only on `4xx` / quantity change, added `Open My Bookings` recovery guidance (`27b2ceb`, `ed8972b`) |
| `EventsDiscoveryPage` dropped concurrent URL query updates in same render tick | React Router `setSearchParams((prev) => ...)` read the pre-commit closure `searchParams`, causing rapid filter updates (`Category` + `Min price`) to overwrite each other | Serialized query mutations via `pendingParamsRef` + `commitSearchParams` helper (`da08e30`, `9c491ce`) |
| PDF `Helvetica` dropped `₹` glyphs; QR code used `/admin/tickets/verify`; idempotent retries re-queued emails | Type1 Helvetica lacks `U+20B9`; frontend route is `/admin/verify`; `bookings/router.py` scheduled notification even on idempotent replay | Unicode TTF registration in `reportlab_renderer.py`, canonical `/admin/verify?token=` + URL extractor in `tickets/service.py`, `create_booking_with_status()` dedupe (`8cefa75`, `fcb5720`) |
| `downloadBookingTicketPdf` failed silently on 409 JSON `Blob` and ignored logout abort; `EventDetailsPage` A→B navigation race | Synchronous `normalizeApiError` skipped `Blob`/`ArrayBuffer`; `EventDetailsPage` lacked `AbortController`/`requestSeq`; `AdminVerifyTicketPage` lacked `?token=` / `Clear`; missing `OfflineBanner` & `Try Again` | `normalizeApiErrorAsync`, `sessionEpoch` abort, `?token=` auto-verify + `Clear`, `AbortController` + seq check, `OfflineBanner`, `Try Again` boundary recovery (`e24b6b4`, `0b7c626`) |
