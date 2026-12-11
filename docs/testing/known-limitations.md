# Known Limitations & Environment Prerequisites

1. **Cross-Browser Playwright Projects (`firefox`, `webkit`) & Mobile Scope**:
   - Desktop `chromium` (`5 / 5 passed`, `33.0s`) and responsive `mobile-chrome` (`2 / 2 passed` on `--grep "Live Customer"`, `14.9s`) Playwright suites pass against live PostgreSQL `17.12`, FastAPI, and Vite, alongside captured responsive viewports in `docs/screenshots/` (`320px–1920px`).
   - Desktop `firefox` and `webkit` Playwright binaries are not installed in this local Windows environment (**Not Executed**). Running non-customer desktop admin selectors directly on the `mobile-chrome` emulator hits mobile collapsed menu differences (admin nav collapsed under `"Open admin menu"`) and lazy chunk load races (`evently.spec.ts:225`, `:740`).
2. **Mutation Testing & Benchmark Runtime Constraints**:
   - Automated mutation testing (`mutmut` / `Stryker`) was **Not Executed** locally due to runtime cost; mitigated via explicit boundary tests, database `CHECK` constraints, and independent `>=90%` statement+branch enforcement.
   - Local loopback throughput tests (`scripts/benchmark_local.py`) disable IP rate limiting (`RATE_LIMIT_ENABLED=false`) exclusively in temporary test instances and measure single-machine behavior, not cloud cluster scalability.
2. **Local SMTP Delivery Verification & Email Failure Path**:
   - The default local runtime uses `EMAIL_BACKEND=console` with post-commit isolation. MIME construction, CRLF header injection protection, template escaping, STARTTLS SMTP client behavior, and SMTP failure isolation are verified in `backend/tests/unit/test_notifications_email.py`; an external live SMTP server (such as Mailpit) was not started separately in this phase.
3. **Production Preview CORS Origin**:
   - `backend/.env.example` configures `CORS_ALLOWED_ORIGINS=["http://localhost:5173"]` for Vite dev mode. When testing `npm run preview` (`http://localhost:4173`) against the live FastAPI backend, include `"http://localhost:4173"` in `CORS_ALLOWED_ORIGINS` in `backend/.env`.
4. **Single-Process Rate Limiter & Cross-Tab Logout**:
   - `InMemoryRateLimiter` protects local/single-worker FastAPI instances (multi-worker deployments would need a shared counter store).
   - Access JWTs stay strictly in Zustand memory (`useAuthStore`), so reloading a tab restores the session silently via the `HttpOnly` refresh cookie (`POST /api/auth/refresh`); closing/logging out in one tab is not actively broadcast to other open tabs via `BroadcastChannel`.
5. **Production Dependency Audit Note (`zod`)**:
   - `npm audit --omit=dev` reports one high-severity advisory (`GHSA-mrhx-c7xc-m3w5` on `zod <4.6.6` regarding oversized collection memory usage). Upgrading resolves it only via a major version jump to `zod@4.x`; review `@hookform/resolvers` schema compatibility before migrating to Zod v4.
