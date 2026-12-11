# Full-Stack Playwright End-to-End Acceptance Report (Part 6 — Section 7)

**Execution Date:** 2026-12-11  
**Test Environment:** Windows (`win32`), Vite Dev Server (`http://localhost:5173`), FastAPI E2E Server (`http://127.0.0.1:8000`, `RATE_LIMIT_ENABLED=false`, `EMAIL_BACKEND=fake`), Isolated PostgreSQL `17.12` Test Database (`event_booking_test`, Alembic `head`)  
**Machine-Readable Report:** `frontend/test-results/e2e-results.xml` (JUnit XML) + Playwright HTML report

---

## 1. Browser Execution Matrix

| Browser Project | Command Executed | Passed | Failed | Skipped | Duration | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **Desktop Chromium** (`chromium`) | `npx playwright test --project=chromium` | **5** | 0 | 0 | `39.2s` | Full customer, admin, media, QR, concurrency & fault-recovery acceptance |
| **Mobile Chrome** (`mobile-chrome`, Pixel 5) | `npx playwright test --project=mobile-chrome --grep "Live Customer"` | **2** | 0 | 0 | `16.8s` | Responsive mobile guest/auth/search/booking/PDF/cancellation + WCAG scans |
| **Desktop Firefox** (`firefox`) | — | 0 | 0 | 0 | — | **Not Executed** (`firefox` Playwright binary not installed locally) |
| **Desktop WebKit** (`webkit`) | — | 0 | 0 | 0 | — | **Not Executed** (`webkit` Playwright binary not installed locally) |

---

## 2. Executed End-to-End Scenarios (`frontend/e2e/evently.spec.ts`)

1. **`guest redirects to login and passes WCAG 2.2 AA accessibility check`** (`chromium`, `mobile-chrome`):
   - Verifies unauthenticated `/` routes to `/login` and passes `@axe-core/playwright` with `0` WCAG violations.
2. **`complete customer lifecycle: register, login, search, atomic booking, PDF ticket, cancel, seat restore, and 403 guard`** (`chromium`, `mobile-chrome`):
   - Registers & logs in fresh synthetic customer in PostgreSQL `event_booking_test`.
   - Verifies sold-out event (`The Midnight Stage`) booking disabled; runs WCAG scan (`0` violations) on live `/events`.
   - Applies combined `GET /api/events/search` filters (`venue`, `category`, `min_price`, `max_price`, `sort`) and proves URL state persistence across full `page.reload()`.
   - Books `2` tickets atomically, downloads binary PDF ticket via browser download event, verifies `/admin` navigation lands on `/forbidden` with session intact, verifies seat decrement & restoration in PostgreSQL after cancellation, verifies zero JWT storage in `localStorage`/`sessionStorage`, and confirms responsive `scrollWidth <= innerWidth + 1` plus post-logout protected route redirect.
3. **`admin manages events/media/seats/price/QR while enforcing registration role injection guard, direct RBAC API refusal, and cross-account isolation`** (`chromium`):
   - Triple independent browser contexts (`Admin`, `Customer A`, `Customer B`).
   - Admin logs in (`/admin` WCAG `0` violations), uploads valid PNG image (converted to WebP cover & rendered with `naturalWidth > 0` for customers), tests duplicate `event_code` `409` rejection, adds `+20` seats (`100 → 120`), Customer books `3` tickets & downloads verified PDF (`pypdf` text extraction confirming title/reference), Admin raises price (`₹1,000 → ₹1,500`) without altering Customer's historical `₹3,000.00` total.
   - Verifies signed QR verification at `/admin/verify` (tampered signature rejected, valid booking accepted, invalidated immediately after booking cancellation).
   - Verifies active-booking `DELETE` refusal (`409`), public registration role-injection rejection (`422`), Customer B IDOR blocking (`404` cancel / `404` ticket / `403` event creation), and sold-out `0/2` -> admin `add-seats +3` -> customer re-book recovery & clean soft-delete teardown.
4. **`CONCURRENT-E2E-001 & CANCEL-E2E-006: simultaneous 5-seat booking race and admin non-owner denial`** (`chromium`):
   - Independent browser contexts `Customer A` and `Customer B` issue simultaneous `Promise.all` `POST /api/events/{id}/book` (`4` tickets each against `5` seats) -> exact `[201, 409]` outcome, `seats_available == 1`.
   - Verifies `CANCEL-E2E-006`: Admin attempting to cancel Customer's booking is rejected with `404` (ownership rule enforced even against administrators), followed by clean owner cancellation and delete teardown.
5. **`RELIABILITY-E2E-001/006 (Fault Injection): event list recovery and lost post-commit booking response`** (`chromium`):
   - Fault 1: Aborts initial `GET /api/events` request once -> verifies `ErrorState` + `"Try again"` recovers real PostgreSQL events cleanly.
   - Fault 2: Forwards `POST /api/events/{id}/book` (`2` tickets) via `route.fetch()` so PostgreSQL commits atomically, then aborts the HTTP response before it reaches the browser -> verifies `BookEventDialog` surfaces `"Open My Bookings"` recovery guidance instead of blind double submission or false failure, and `/bookings` shows the exact committed single booking.

---

## 3. Authoritative PostgreSQL Post-Run Audits

After all Playwright runs completed, SQL invariant checks confirmed zero inventory mismatches in both isolated databases:
- **`event_booking_test`:** `TEST_DB_AUDIT_VIOLATIONS=0` (`events.total_capacity == events.seats_available + SUM(confirmed bookings.tickets)`)
- **`event_booking`:** `DEV_DB_AUDIT_VIOLATIONS=0`
- **Responsive Viewport Matrix (`320px`, `375px`, `768px`, `1024px`, `1440px`, `1920px`):** `0` unexpected horizontal overflow; verified captures saved in [docs/screenshots/](../screenshots/).
