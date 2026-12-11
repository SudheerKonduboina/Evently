# Frontend Test Report & Quality Gate Results

> All results below reflect commands actually executed after final source and test edits. No results or E2E runs have been extrapolated or fabricated.

## 1. Environment & Dependency Versions

- **Node.js:** `v20.11.0`
- **npm:** `10.2.4`
- **Core Packages (`frontend/package-lock.json`):** React `19.3.1`, React DOM `19.3.1`, Vite `6.4.6`, Tailwind CSS `4.3.5` (`@tailwindcss/vite`), TypeScript `5.8.3`, Zustand `5.1.0`, React Router DOM `7.18.7`, Axios `1.22.0`, React Hook Form `7.93.0`, Zod `3.25.76`, Lucide React `0.487.0`.
- **Verification Tooling:** Vitest `3.2.7`, `@vitest/coverage-v8` `3.2.7`, React Testing Library `16.3.3`, MSW `2.15.0`, ESLint `9.39.5`, Playwright `1.66.0`, `@axe-core/playwright` `4.14.1`.

## 2. Quality Gate Results

| Quality Gate | Command | Outcome | Notes |
| :--- | :--- | :--- | :--- |
| TypeScript Check | `npm run typecheck` | **Passed** (`0` errors) | Strict `tsconfig.app.json` + `tsconfig.node.json` |
| Static Linting | `npm run lint` | **Passed** (`0` errors, `0` warnings) | ESLint flat config + React Hooks rules |
| Automated Test Suite | `npm run test:coverage` | **Passed** (`12` test files, `53 / 53` tests) | Unit, component, store, route guard, and MSW HTTP integration tests |
| Production Build | `npm run build` | **Passed** (`1737` modules in `16.77s`) | Emits code-split chunks + `dist/index.html` |
| Local Production Preview | `npm run preview` (`http://localhost:4173/`) | **Passed** (`HTTP 200`) | Verified compiled SPA serving locally |
| Bundle Secret Scan | `Select-String dist/assets/*.js` | **Passed** (`0` matches) | No backend/JWT/DB/SMTP secrets in compiled bundle |
| Production Dependency Audit | `npm audit --omit=dev` | **1 High Advisory** | `zod <4.6.6` (`GHSA-mrhx-c7xc-m3w5`); upgrade requires Zod v4 breaking change (`npm audit fix --force` avoided intentionally) |
| Full-Stack Playwright E2E | `npm run test:e2e` | **Pending / Not Executed** | Blocked by absence of running PostgreSQL + FastAPI backend in this local environment; real E2E spec implemented at `frontend/e2e/evently.spec.ts` |

## 3. Measured V8 Coverage (`npm run test:coverage`)

| Metric | Target | Actual | Status |
| :--- | :---: | :---: | :--- |
| Statements | ≥ 90% | **95.07%** | **Pass** |
| Branches | ≥ 85% | **85.20%** | **Pass** |
| Functions | ≥ 90% | **91.54%** | **Pass** |
| Lines | ≥ 90% | **95.07%** | **Pass** |

## 4. Test Suite Inventory

1. `src/utils/__tests__/env.test.ts` (5 tests) — `VITE_API_BASE_URL` parsing, defaults, protocol validation, `/api` prefix enforcement.
2. `src/utils/__tests__/formatters.test.ts` (6 tests) — INR currency formatting, `Asia/Kolkata` date/time display and `datetime-local` roundtrip conversion, media origin resolution.
3. `src/utils/__tests__/errors.test.ts` (4 tests) — FastAPI `{ success: false, error }` envelope normalization, timeouts, network failures, safe `sanitizeReturnPath` redirect checks.
4. `src/stores/__tests__/auth.store.test.ts` (5 tests) — Refresh restoration, concurrent single-flight refresh, `503` recovery error state, `sessionEpoch` race protection against obsolete refresh responses, memory-only JWT storage.
5. `src/services/__tests__/apiClient.test.ts` (3 tests) — Bearer header injection, single silent `401` refresh retry, `AppApiError` normalization.
6. `src/components/__tests__/ui.test.tsx` (4 tests) — Accessible form labels/errors, `Dialog` Escape/close, `Pagination`/`Alert`/`ToastContainer`, `AppErrorBoundary`.
7. `src/routes/__tests__/RouteGuards.test.tsx` (4 tests) — Session initializing spinner, guest/protected/admin guards, `403` isolation without session loss.
8. `src/features/auth/__tests__/authPages.test.tsx` (5 tests) — Registration 15-char password validation, `409` duplicate email, customer & admin login routing, `401` credential error display.
9. `src/features/events/__tests__/eventsDiscovery.test.tsx` (6 tests) — Upcoming discovery, sold-out/started disablement, combined `GET /api/events/search`, chips/clear filters, pagination, error retry, `EventDetailsPage` 404 & fallback.
10. `src/features/bookings/__tests__/bookingsWorkflow.test.tsx` (4 tests) — Whole-number booking validation, `Idempotency-Key` submission, `409` seat conflict, `MyBookingsPage` filter/sort/cancel/duplicate-cancel prevention, binary PDF `blob:` download + `URL.revokeObjectURL` cleanup.
11. `src/features/admin/__tests__/adminWorkflows.test.tsx` (3 tests) — `AdminEventsPage` table/cards, `Add seats`, `409 EVENT_HAS_ACTIVE_BOOKINGS` delete protection, `AdminEventFormPage` create & `409 DUPLICATE_EVENT_CODE`, MIME validation, `AdminVerifyTicketPage`.
12. `src/app/__tests__/AppAssembly.test.tsx` (4 tests) — `SessionInitializer` recovery retry, `CustomerLayout` & `AdminLayout` responsive navigation/logout, `AdminDashboardPage`, edit event (`seats_available` omitted) + media upload/remove, `BookingDetailsPage`, `App` shell, `403`, `404`.

## 5. Acceptance Readiness Classification

**Status:** **Conditionally Ready for Full-Stack Acceptance Review**

All mandatory frontend workflows, type contracts, security boundaries, responsive layouts, accessibility semantics, production build, and Vitest/MSW test gates (`53/53` passing, `95.07%` statements/lines) are implemented and verified. Full-stack Playwright E2E and screenshot verification remain pending until a local PostgreSQL service and FastAPI server are running.
