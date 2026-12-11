# Frontend Test Report & Quality Gate Results (Part 6 — Section 6)

> All results below reflect commands actually executed after final source and test edits (`vite.config.ts`, `vitest.config.ts`, and `frontend/src/**`). Zero test results or coverage percentages are extrapolated or fabricated.

## 1. Environment & Dependency Versions

- **Node.js:** `v20.11.0` (local)
- **Operating System:** Windows (`win32`)
- **Core Packages (`frontend/package.json`):** React `19.1.0`, React DOM `19.1.0`, Vite `6.2.6` / `6.4.6`, Tailwind CSS `4.1.3`, TypeScript `5.8.3`, Zustand `5.0.3`, React Router DOM `7.5.0`, Axios `1.8.4`, React Hook Form `7.56.0`, Zod `3.24.2`, Lucide React `0.487.0`.
- **Verification Tooling:** Vitest `3.1.1` / `3.2.7`, `@vitest/coverage-v8`, React Testing Library `16.3.0`, User Event `14.6.1`, Jest DOM `6.6.3`, MSW `2.7.5`, jsdom `26.1.0`, ESLint `9.24.0`, Playwright `1.51.1`, `@axe-core/playwright` `4.10.1`.

---

## 2. Quality Gate Results

| Quality Gate | Command | Outcome | Notes |
| :--- | :--- | :--- | :--- |
| TypeScript Check | `npm run typecheck` | **Passed** (`0` errors) | Strict `tsc -b --noEmit` |
| Static Linting | `npm run lint` | **Passed** (`0` errors, `0` warnings) | ESLint flat config + React Hooks rules |
| Automated Test Suite | `npm run test:coverage` | **Passed** (`12` test files, **`83 / 83`** tests, `0` skipped, `31.37s`) | Unit, component, Zustand store, route guard, security regression & MSW integration |
| Coverage Thresholds | `vitest.config.ts` (`>= 90%` global) | **Passed** | Enforces Statements ≥90%, Branches ≥90%, Functions ≥90%, Lines ≥90% |
| Production Build | `npm run build` | **Passed** (`1738` modules in `5.59s`) | `tsc -b && vite build` emits `dist/` chunks cleanly |
| Bundle Secret Scan | `Select-String frontend/dist/assets/*.js` | **Passed** (`0` matches) | Zero `JWT_SECRET`, `TICKET_SIGNING_SECRET`, or DB URL leaks |
| Dependency Audit | `npm audit --omit=dev` | **1 High Advisory** | `zod <4.6.6` (`GHSA-mrhx-c7xc-m3w5`); upgrade requires Zod v4 (`4.6.7`, breaking major deferred) |

---

## 3. Measured V8 Coverage (`npm run test:coverage`)

| Metric | Target (`vitest.config.ts`) | Actual | Status |
| :--- | :---: | :---: | :--- |
| Statements | ≥ 90% | **97.66%** | **Pass** |
| Branches | ≥ 90% | **90.09%** | **Pass** |
| Functions | ≥ 90% | **94.19%** | **Pass** |
| Lines | ≥ 90% | **97.66%** | **Pass** |

### Representative Module Coverage Highlights
- `LoginPage.tsx` & `RegisterPage.tsx`: **`100%`** statements / **`100%`** branches / **`100%`** functions
- `auth.schemas.ts` & `auth.service.ts`: **`100%`** statements / **`100%`** branches / **`100%`** functions
- `ForbiddenPage.tsx` & `NotFoundPage.tsx`: **`100%`** across all 4 metrics
- `RouteGuards.tsx`: **`92.24%`** statements / **`91.30%`** branches (`initializing` loading screen, guest/user/admin guards)
- `auth.store.ts`: **`99.15%`** statements / **`93.33%`** branches (single-flight refresh, `sessionEpoch` race guard, memory-only JWT)
- `EventsDiscoveryPage.tsx`: **`99.04%`** statements / **`85.40%`** branches (debounced search, URL query accumulation, stale response protection, empty vs search-empty states, XSS escaping)
- `EventCard.tsx`: **`97.72%`** statements / **`93.75%`** branches (sold-out disablement, image error fallback)
- `BookEventDialog.tsx`: **`97.08%`** statements / **`90.62%`** branches (`Idempotency-Key` preservation vs rotation on qty change, fractional/out-of-bounds checks, authoritative backend pricing)
- `MyBookingsPage.tsx`: **`98.10%`** statements / **`90.14%`** branches (filters, sort, cancel dismissal, `409` duplicate cancel, XSS rendering safety)
- `AdminEventsPage.tsx`: **`98.40%`** statements / **`91.66%`** branches (`Add seats` validation, `204` delete, `409` active-booking protection, error recovery)
- `AdminVerifyTicketPage.tsx`: **`97.48%`** statements / **`95.23%`** branches (auto-verify `?token=`, Clear reset, cancelled partial metadata & HTTP errors)

---

## 4. Test Suite Inventory (`83` Executed Tests)

1. `src/utils/__tests__/env.test.ts` (5 tests) — `VITE_API_BASE_URL` defaults, `/api` prefix enforcement, URL origin extraction.
2. `src/utils/__tests__/formatters.test.ts` (6 tests) — INR zero/decimal formatting, `Asia/Kolkata` conversions, media URL resolution.
3. `src/utils/__tests__/errors.test.ts` (6 tests) — FastAPI error envelopes, timeouts, offline errors, `sanitizeReturnPath` (blocking `https:`, `//`, `\\`, `javascript:`), async Blob/ArrayBuffer decoding.
4. `src/stores/__tests__/auth.store.test.ts` (6 tests) — Memory-only JWT isolation, concurrent single-flight refresh, `503` recovery error, `sessionEpoch` protection on logout/late failure.
5. `src/services/__tests__/apiClient.test.ts` (4 tests) — Origin-restricted Bearer header attachment, single-flight `401` retry, external origin token suppression, error normalization.
6. `src/components/__tests__/ui.test.tsx` (6 tests) — Accessible form labels/`aria-invalid`, `Dialog` Escape & closed state, `Pagination` first/last/single-page boundaries, `OfflineBanner` window online/offline listeners, `ToastContainer`, `AppErrorBoundary`.
7. `src/routes/__tests__/RouteGuards.test.tsx` (5 tests) — `initializing` loading states across `ProtectedRoute`/`AdminRoute`/`GuestRoute`, guest redirect with `returnTo`, customer `/admin` refusal without session loss.
8. `src/features/auth/__tests__/authPages.test.tsx` (8 tests) — Empty submit validation (zero network calls), 15-char non-blank password policy, `registeredEmail` state prefill, admin routing, `401`/`409`/network failure handling, unsafe `returnTo` blocking.
9. `src/features/events/__tests__/eventsDiscovery.test.tsx` (13 tests) — Upcoming catalog, sold-out/started disablement, combined `GET /api/events/search`, `date_from`/`date_to`/`min_price=0`/category/venue filters, inverted price `422` error, chip removal, mobile filter toggle, stale search response ordering, rapid `EventDetailsPage` A→B race, XSS text escaping.
10. `src/features/bookings/__tests__/bookingsWorkflow.test.tsx` (10 tests) — Whole-number validation (0, >available, fractional `1.5`), authoritative price mismatch, uncertain 503 `Idempotency-Key` preservation vs rotation on quantity edit, `MyBookingsPage` filters/sort/cancel dismissal/409/error retry, `BookingDetailsPage` 404/cancelled hide/PDF errors, Blob download + `URL.revokeObjectURL`, logout abort.
11. `src/features/admin/__tests__/adminWorkflows.test.tsx` (8 tests) — Admin table, `Add seats`, `409` delete protection & `204` delete, duplicate code conflict, client-side MIME + >5MB upload guards, negative price/seats checks, image removal failure preservation, QR verify + `?token=` auto-verify + Clear + cancelled metadata.
12. `src/app/__tests__/AppAssembly.test.tsx` (6 tests) — `SessionInitializer` retry recovery, `CustomerLayout` desktop/mobile nav drawer, `AdminLayout`, `AdminDashboardPage`, edit event payload omission (`seats_available`), `App` offline/boundary integration, `ForbiddenPage` role links, `NotFoundPage`.

---

## 5. Known jsdom Scope Boundaries

Vitest + `jsdom` does not emulate real browser layout/reflow, native CSS contrast, cross-tab cookies (`HttpOnly`/`SameSite`), or real browser PDF downloads; those behaviors are verified against live PostgreSQL + FastAPI + Vite in [e2e-test-report.md](e2e-test-report.md).
