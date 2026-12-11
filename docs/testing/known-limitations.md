# Known Limitations & Environment Prerequisites

1. **PostgreSQL Dependency for Live Full-Stack Runs & E2E Tests**:
   - The FastAPI backend requires a running PostgreSQL service (`DATABASE_URL` and `TEST_DATABASE_URL`). Because PostgreSQL is not running in the current local shell environment, full-stack Playwright E2E tests (`frontend/e2e/evently.spec.ts`) and live PostgreSQL integration/concurrency backend tests (`backend/tests/integration/test_postgres_integration.py`, `backend/tests/concurrency/test_postgres_concurrency.py`) have not yet been executed against a live database instance.
   - Live browser screenshots (`docs/screenshots/`) are intentionally omitted until captured from a live full-stack session rather than fabricated.
2. **Production Preview CORS Origin**:
   - `backend/.env.example` configures `CORS_ALLOWED_ORIGINS=["http://localhost:5173"]` for Vite dev mode. When testing `npm run preview` (`http://localhost:4173`) against the live FastAPI backend, include `"http://localhost:4173"` in `CORS_ALLOWED_ORIGINS` in `backend/.env`.
3. **Production Dependency Audit Note (`zod`)**:
   - `npm audit --omit=dev` reports one high-severity advisory (`GHSA-mrhx-c7xc-m3w5` on `zod <4.6.6` regarding oversized collection memory usage). Upgrading resolves it only via a major version jump to `zod@4.x`; review `@hookform/resolvers` schema compatibility before migrating to Zod v4.
4. **In-Memory Access JWT Lifecycle**:
   - Access JWTs are intentionally stored only in Zustand memory (`useAuthStore`) rather than `localStorage` or `sessionStorage`. Reloading a tab restores the session silently via the `HttpOnly` refresh cookie (`POST /api/auth/refresh`) only when the backend server is reachable and cookies are permitted for the configured origin.
