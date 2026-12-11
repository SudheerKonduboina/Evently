# Submission Packaging, Demonstration & Interview Readiness Guide (Part 7 — Section 10)

**Target Revision:** Branch `main` (`8ac6fa8+`) · **Remote:** `https://github.com/SudheerKonduboina/Evently.git`

---

## 1. Fresh-Clone Reproducibility & Secret Scan Verification

Executed directly against an isolated clone of committed `HEAD` (`git clone --no-local . <temp_dir>` at `8ac6fa8`):

- **Tracked Secret Scan:** `267` committed files scanned against AWS/PAT/private-key/JWT literal signatures -> **`0` findings**; `0` `.env`, `.venv/`, or `node_modules/` directories present in the fresh clone.
- **Database Migration from Empty Schema:** Dropped and recreated `public` schema in disposable `event_booking_test`, ran `alembic upgrade head` (`0001` -> `0002` -> `0003`) and `alembic check` (`No new upgrade operations detected.`).
- **Backend & Frontend Clean Build:** `ruff check .` passed, `pytest tests/unit` passed **`87/87`**, `npm ci` installed **`421` packages** cleanly (after syncing `frontend/package-lock.json` at `8ac6fa8`), `tsc -b --noEmit` passed, and `vite build` bundled `1738` modules in `4.81s`.

---

## 2. Official Submission Options (Choose One After Final Review)

*Before submitting, ensure `prompts/` includes your exported AI session logs and replace the candidate reflection placeholders in `README.md` (`## My AI Usage`).*

### Option A — Public GitHub Repository (`origin/main`)
1. Confirm `git status` is clean and all commits are pushed (`git push origin main`).
2. Verify the repository renders cleanly in a logged-out browser (`README.md`, screenshots in `docs/screenshots/`, `docs/testing/final-qa-readiness-report.md`, and `prompts/`).

### Option B — Offline Git Bundle (Private Submission)
Generate and verify a self-contained bundle **outside** the tracked repo tree (`.gitignore` excludes `*.bundle`):
```powershell
git bundle create ..\Sudheer-Konduboina.bundle --all
git bundle verify ..\Sudheer-Konduboina.bundle
git bundle list-heads ..\Sudheer-Konduboina.bundle
git clone ..\Sudheer-Konduboina.bundle ..\evently-bundle-check
```

---

## 3. Sanitized Submission Message Template

> **Subject:** Event Ticket Booking System Assessment Submission — Evently  
> Dear Hiring Team,  
> I have completed the Event Ticket Booking System assessment (**Evently**) using FastAPI, PostgreSQL, React 19, Tailwind CSS, and Zustand.  
> **Repository / Artifact:** `<Verified Public GitHub URL or Uploaded Bundle Reference>`  
> The submission includes the full source code, local setup guide (`README.md`), Alembic migrations, automated test suites (`backend/` Pytest + PostgreSQL concurrency tests, `frontend/` Vitest + Playwright E2E), verified reports under `docs/testing/`, screenshots (`docs/screenshots/`), and AI usage disclosure (`## My AI Usage` + `prompts/`).  
> Best regards,  
> Sudheer Konduboina

---

## 4. 10-Minute Live Technical Demonstration Plan *(Illustrative timing)*

1. **`0:00–1:30` Context & Architecture:** Local React SPA (`:5173`) -> FastAPI modular monolith (`:8000`) -> PostgreSQL `17.12` (`:5432`) + local WebP media directory; explain separation between routers, services, protocols/repositories, and `UnitOfWork`.
2. **`1:30–3:30` Customer Journey:** Register (`15`-char password check), login (memory-only JWT + HttpOnly refresh cookie), combined search filters + URL persistence, booking with total calculation, PDF download, and cancellation seat restoration.
3. **`3:30–5:00` Administrator & Ownership Enforcement:** CLI-provisioned admin login (`create_admin`), create/edit event, duplicate `event_code` rejection (`409`), PNG upload -> WebP preview, `add-seats`, and QR `/admin/verify` reflecting live PostgreSQL status (`confirmed` -> `cancelled`).
4. **`5:00–7:30` Concurrency, Constraints & TDD Evidence:** Walk through `BookingService.create_booking_with_status` (`SELECT ... FOR UPDATE`), `cancel_booking` (`Event -> Booking` lock order), `40P01`/`55P03` SQLSTATE translation (`bc4550f` -> `6a3c6e6`), and `test_postgres_concurrency.py` `20`-thread storm (`10/10` seats conserved).
5. **`7:30–10:00` AI Transparency & Scope:** Review `## My AI Usage`, `prompts/`, and honest scope boundaries (local benchmarks, no payment processing, best-effort post-commit email).

---

## 5. Technical Code-Walkthrough & Independent Understanding Map

Use this map to test your own understanding without relying on memorized scripts:

- **Booking Atomicity & Lock Ordering:** Walk through [`booking service`](../../backend/app/modules/bookings/service.py) and [`unit_of_work.py`](../../backend/app/database/unit_of_work.py) — explain why `events` locks before `bookings`, why `now >= event.event_datetime` is checked *after* locking, and why `UnitOfWork.__exit__` catches `OperationalError` (`40P01`/`40001`/`55P03`).
- **Database Integrity vs Application Validation:** Review [`bookings/models.py`](../../backend/app/modules/bookings/models.py) and [`events/models.py`](../../backend/app/modules/events/models.py) — explain PostgreSQL `CHECK (total_price = unit_price * tickets)` and `seats_available <= total_capacity`.
- **Auth, CSRF & Cross-Account Privacy:** Trace [`auth/router.py`](../../backend/app/modules/auth/router.py), [`auth.store.ts`](../../frontend/src/stores/auth.store.ts), and `get_by_id_and_owner` (`404` vs `403` concealment).
- **Frontend Resilience:** Trace `Idempotency-Key` recovery in [`BookEventDialog.tsx`](../../frontend/src/features/bookings/components/BookEventDialog.tsx) and `pendingParamsRef` filter race handling in [`EventsDiscoveryPage.tsx`](../../frontend/src/features/events/pages/EventsDiscoveryPage.tsx).
- **Recommended Solo Practice Exercises:** *(Try on a temporary scratch branch cleanly)* (a) Add a max-tickets-per-booking rule with Red->Green TDD across Pydantic + service + UI; (b) trace a PostgreSQL `lock_timeout` failure log using `X-Request-ID`.
