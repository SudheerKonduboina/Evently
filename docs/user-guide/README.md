# Evently User Manual & Reviewer Walkthrough (Part 7 — Section 6)

Welcome to the end-user and reviewer guide for **Evently** (`http://localhost:5173`). Every route, button label, validation rule, and limitation below matches the verified application source code.

> **Important Product Scope Notes:**
> - **No Payments or Refunds:** Ticket totals reflect reservation cost only (`INR`). Confirmed bookings do not process online payments, and cancellations restore seats without issuing financial refunds.
> - **Single-Booking Ticket Semantics:** One PDF ticket and one HMAC-SHA256 QR token represent the full booking (`tickets` count). `/admin/verify` validates signature integrity and live `confirmed` status in PostgreSQL; turnstile check-in / single-use redemption is out of scope.
> - **Local Notifications:** Registration welcome and booking confirmation emails run post-commit through `EMAIL_BACKEND` (`console`, `smtp`, or `fake`). Missing email delivery in console mode does not mean registration or booking failed.

---

## 1. Navigation & Role Capabilities

| Action | Guest | Customer (`user`) | Administrator (`admin`) |
| :--- | :---: | :---: | :---: |
| Register (`/register`) & Login (`/login`) | Yes | Log out first | Log out first |
| Browse & Search Upcoming Events (`/events`, `/events/:id`) | Redirected to `/login` | Yes | Yes |
| Book Tickets (`POST /api/events/{id}/book`) | No | Yes | Yes *(for self)* |
| View, Cancel & Download **Own** Bookings (`/bookings`, `/bookings/:id`) | No | Yes | Own bookings only (`404` on others) |
| Administrator Dashboard & Event CRUD (`/admin`, `/admin/events*`) | No | Blocked (`/forbidden` + API `403`) | Yes *(provisioned via CLI only)* |
| QR Verification (`/admin/verify`) & Media Uploads | No | Blocked (`403`) | Yes |

- **Customer Navigation (`CustomerLayout`):** Top bar exposes **Evently** (`/events`), **Explore Events**, **My Bookings**, conditional **Admin Console** (admins only), and **Sign out**. On mobile screens, the header collapses into **Open navigation menu**.
- **Administrator Navigation (`AdminLayout`):** Sidebar exposes **Dashboard** (`/admin`), **Manage Events** (`/admin/events`), **Create Event** (`/admin/events/new`), **Verify Ticket** (`/admin/verify`), customer link back to `/events`, and **Sign out** (collapsed under **Open admin menu** on mobile).

---

## 2. Customer Guide

### 2.1 Registration & Login (`/register`, `/login`)
1. Open `/register`, enter **Full name** (`1–120` chars), **Email address**, **Password** (`15–128` characters; all-whitespace passwords are rejected), and **Confirm password**, then click **Create account**.
2. Public registration unconditionally assigns `role="user"`. After success, you are navigated cleanly to `/login` with a confirmation notice.
3. On `/login`, enter your registered email and password and click **Sign in**. Customers route to `/events`; administrators route to `/admin`.
4. **Session Reload & Logout:** Access JWTs remain strictly in Zustand RAM (`0` tokens in `localStorage`/`sessionStorage`). Reloading a tab silently restores your session via the `HttpOnly` refresh cookie (`POST /api/auth/refresh`); clicking **Sign out** revokes the server refresh session and redirects to `/login`.

### 2.2 Event Discovery, Search & Filtering (`/events`, `/events/:id`)
1. `/events` lists upcoming non-deleted events ordered by date (including visible **Sold out** cards whose **Book tickets** action is cleanly disabled).
2. Filter controls combine with **AND** semantics and persist inside the URL query string across page reloads:
   - **Event name** & **Venue** (debounced case-insensitive partial match)
   - **Category** (`concert`, `conference`, `sports`, `theatre`, `workshop`, `technology`, `education`, `business`, `festival`, `entertainment`, `other` + quick category buttons)
   - **Date range** (`date_from`, `date_to` interpreted in `Asia/Kolkata` calendar days)
   - **Price range** (`min_price`, `max_price` in INR; inverted ranges are rejected cleanly)
   - **Sort order:** `Soonest first`, `Latest first`, `Price: Low to high`, `Price: High to low`, `Most seats available`
3. Click any individual active filter chip or **Clear filters** to reset cleanly, or click an event title to view full details on `/events/:id`.

### 2.3 Ticket Booking & Network Recovery
1. On any upcoming available event card or `/events/:id`, click **Book tickets**.
2. Enter a whole-number ticket count (`>= 1` and `<= seats_available`). Fractional (`1.5`), zero (`0`), or negative inputs are blocked before submission and rejected by the server (`422`) without modifying inventory.
3. Review the unit price and live estimated total (`ticket_price × tickets`), then confirm. The server locks the event row, revalidates start time & live inventory, and stores the authoritative total.
4. **Lost Network Response Recovery:** If a booking request times out or drops after dispatch, Evently retains your `Idempotency-Key` (until you edit quantity) and surfaces **Open My Bookings** guidance so you verify whether the booking committed before retrying—preventing accidental duplicate reservations.

### 2.4 My Bookings, Ticket PDF Download & Cancellation (`/bookings`, `/bookings/:id`)
1. Open **My Bookings** to filter (`All`, `Confirmed`, `Cancelled`), search by booking reference or event, and review persisted historical totals (`unit_price` locked at booking time never changes if event price rises later).
2. Click **Download ticket** on any `confirmed` booking to fetch an A4 PDF containing your `BKG-*` reference, schedule (`Asia/Kolkata`), historical total, and signed QR code. Keep ticket PDFs private.
3. Click **Cancel booking** -> **Confirm cancellation** before `event_datetime` to transition status to `cancelled` and atomically restore reserved seats back to the event. Cancelled bookings disable repeat cancellation (`409 BOOKING_ALREADY_CANCELLED`).

---

## 3. Administrator Guide

1. **Provisioning (`backend/` CLI):** Public registration never grants admin access. Create local administrators interactively via `python -m scripts.create_admin`.
2. **Event Management (`/admin`, `/admin/events`):**
   - **Create Event (`/admin/events/new`):** Supply unique uppercase-normalized **Event code**, **Event name**, **Venue**, **Category**, **Date & time** (`Asia/Kolkata`), **Ticket price** (`>= 0`), **Initial seats** (`>= 0`), optional description, and optional cover image (`JPEG`/`PNG`/`WebP`, `<= 5 MB`, converted cleanly to WebP cover & thumbnail). Duplicate event codes fail with clear `409` conflict feedback.
   - **Edit Event (`/admin/events/:id/edit`):** Updates mutable metadata, price, schedule, or cover image without overwriting seat inventory or past booking totals.
   - **Add Seats:** Click **Add seats** on `/admin/events` to atomically increase capacity and reopen sold-out events.
   - **Delete Event:** Soft-deletes eligible events (`0` confirmed bookings). Events with active confirmed bookings cannot be deleted (`409 EVENT_HAS_ACTIVE_BOOKINGS`).
3. **QR Ticket Verification (`/admin/verify`):** Paste a scanned token (`v1.<id>.<sig>`) or `?token=...` URL. Evently verifies the HMAC-SHA256 signature and queries PostgreSQL `Booking.status` live—immediately reflecting cancellations.

---

## 4. Common Errors & Recovery Reference

| Problem / UI Banner | Likely Cause | Recommended Recovery |
| :--- | :--- | :--- |
| Invalid email or password (`401`) | Mistyped credential or unregistered email | Re-enter email/password cleanly |
| `Please correct the highlighted fields` (`422`) | Password `< 15` chars / blank, decimal tickets, or inverted filter range | Correct highlighted field per rules |
| Duplicate email / event code (`409`) | Normalized email or `event_code` already exists | Sign in instead or choose unique `event_code` |
| Not enough seats available (`409`) | Another customer booked remaining seats first | Refresh availability and pick a smaller count |
| Booking/cancellation blocked after start (`409`) | Server clock passed `event_datetime` | Browse other upcoming events |
| Network error during booking | Dropped response after commit | Click **Open My Bookings** before retrying |
| Unsupported image or size > 5 MB (`413`/`415`) | Non-JPEG/PNG/WebP file or oversized asset | Choose a valid JPEG, PNG, or WebP `<= 5 MB` |

---

## 5. Frequently Asked Questions (FAQ)

- **Can I register as an administrator from `/register`?** No; public signup enforces `role="user"`, and administrators are provisioned strictly through `python -m scripts.create_admin`.
- **Does Evently support password resets or payments?** No; neither feature is part of the implemented local scope.
- **Why does my booked total stay ₹1,000 after an admin changes the ticket price to ₹1,500?** Evently snapshots `unit_price` and `total_price` on `Booking` at reservation commit time.
- **Can an admin cancel another customer's booking?** No; cancellation ownership is strictly limited to the creating customer (`user_id` match; otherwise `404`).
- **Does verifying a QR token check a guest in once?** No; `/admin/verify` validates cryptographic authenticity and committed `confirmed` status without single-use turnstile state.
- **Does Evently require Docker or cloud hosting?** No; it runs natively on local PostgreSQL, FastAPI, and Vite (`React`).

---

## 6. Reviewer 15-Minute Demonstration Walkthrough

1. **Introduction & Setup Check (`1 min`):** Verify PostgreSQL, FastAPI `/api/health/ready`, and Vite (`http://localhost:5173`).
2. **Authentication (`2 min`):** Register a fresh customer on `/register`, test short/blank password rejection, sign in, and confirm protected `/admin` access routes to `/forbidden`.
3. **Administrator Workflow (`3 min`):** Sign in with your CLI-provisioned admin on `/login`, create an event with a PNG/JPEG cover image, verify duplicate `event_code` conflict rejection, edit price metadata, and add seats (`Add seats`).
4. **Discovery, Search & Booking (`3 min`):** Switch to customer context, apply combined search (`name`, `venue`, `category`, price range, reload URL persistence), open details, book `2` tickets, and verify seat decrement.
5. **My Bookings, PDF, QR & Cancellation (`4 min`):** Open `/bookings`, confirm historical price, download PDF ticket, verify QR token on `/admin/verify` (`confirmed`), then cancel as customer and re-verify QR (`cancelled`) + exact seat restoration.
6. **Engineering & Evidence Review (`2 min`):** Inspect [final-qa-readiness-report.md](../testing/final-qa-readiness-report.md), [performance-and-reliability-report.md](../performance/performance-and-reliability-report.md), [system-architecture.md](../architecture/system-architecture.md), and [git-and-ai-compliance.md](../development/git-and-ai-compliance.md).
