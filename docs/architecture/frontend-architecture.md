# Frontend Architecture — Evently

## 1. Technology Stack & Tooling

| Layer | Technology | Role |
| :--- | :--- | :--- |
| UI Framework | React 19 (`react` 19.3.1, `react-dom` 19.3.1) | Declarative SPA views |
| Language | TypeScript 5.8 (`strict: true`) | Compile-time API contract safety |
| Build Tool | Vite 6.4 | Development server & ES module production bundling |
| Styling | Tailwind CSS v4 (`@tailwindcss/vite`) + CSS custom properties | 60-30-10 design system tokens (`#4F46E5`, `#F8FAFC`, `#0F172A`) |
| Routing | React Router v7 (`createBrowserRouter`) | Client routing, route guards, lazy code splitting |
| State | Zustand 5.1 | In-memory auth session & UI toast state |
| Forms & Validation | React Hook Form 7.x + Zod 3.x (`@hookform/resolvers`) | Schema-validated forms |
| HTTP Client | Axios 1.x | Canonical backend client with Bearer injection & refresh retry |
| Icons | Lucide React | Accessible SVG iconography |
| Testing | Vitest 3.x + React Testing Library + MSW 2.x + Playwright + `@axe-core/playwright` | Unit, component, integration, coverage, and E2E verification |

## 2. Directory Structure

```text
frontend/
├── e2e/
│   └── evently.spec.ts                 # Playwright + axe-core full-stack E2E suite
├── src/
│   ├── app/
│   │   ├── App.tsx                     # Root composition (ErrorBoundary, SessionInitializer, RouterProvider, Toasts)
│   │   ├── router.tsx                  # Lazy-loaded route registry
│   │   └── __tests__/AppAssembly.test.tsx
│   ├── components/
│   │   ├── feedback/                   # Alert, AppErrorBoundary, EmptyState, ErrorState, PageHeader, Pagination, RouteLoadingFallback, ToastContainer
│   │   └── ui/                         # Button, Input, Select, Textarea, Badge, Card, Dialog, Skeleton, Spinner
│   ├── config/env.ts                   # Validated public Vite environment config
│   ├── features/
│   │   ├── auth/                       # schemas, services, LoginPage, RegisterPage
│   │   ├── events/                     # services, EventCard, EventsDiscoveryPage, EventDetailsPage
│   │   ├── bookings/                   # services, BookEventDialog, MyBookingsPage, BookingDetailsPage
│   │   └── admin/                      # AdminDashboardPage, AdminEventsPage, AdminEventFormPage, AdminVerifyTicketPage
│   ├── layouts/                        # AuthLayout, CustomerLayout, AdminLayout
│   ├── pages/                          # ForbiddenPage (403), NotFoundPage (404)
│   ├── routes/                         # paths.ts (ROUTES registry), RouteGuards.tsx
│   ├── services/apiClient.ts           # Canonical Axios client with refresh retry & error normalization
│   ├── stores/                         # auth.store.ts (memory-only JWT), ui.store.ts
│   ├── styles/                         # tokens.css, globals.css
│   ├── test/                           # setup.ts, MSW mocks (server.ts, handlers.ts)
│   ├── types/                          # api.ts, auth.ts, event.ts, booking.ts
│   └── utils/                          # errors.ts, formatters.ts, media.ts
├── .env.example
├── eslint.config.js
├── playwright.config.ts
├── tsconfig.json
├── vite.config.ts
└── vitest.config.ts
```

## 3. Application Startup & Authentication Lifecycle

1. `src/main.tsx` validates `#root`, loads `styles/globals.css`, and mounts `<App />`.
2. `<AppErrorBoundary>` wraps the component tree to prevent stack-trace exposure on rendering failures.
3. `<SessionInitializer>` executes `useAuthStore.getState().initializeSession()` once on mount:
   - Calls `POST /api/auth/refresh` with `withCredentials: true` using the `HttpOnly` refresh cookie (`eventpass_refresh_token`).
   - Uses a single-flight `inFlightRefresh` promise plus `sessionEpoch` guard so concurrent refreshes coalesce and obsolete responses cannot restore a logged-out session.
   - Access JWTs remain strictly in Zustand memory (`accessToken: string | null`) and are never written to `localStorage` or `sessionStorage`.
4. `apiClient.ts` attaches `Authorization: Bearer <accessToken>` on outgoing requests, retries once after a `401` refresh (excluding `/auth/*`), and normalizes backend `{ success: false, error: { code, message, details, request_id } }` envelopes into `AppApiError`.

## 4. State Ownership Matrix

| State | Owner | Rationale |
| :--- | :--- | :--- |
| Session status, `user`, `accessToken` | `useAuthStore` (Zustand memory) | Shared across route guards and API interceptors |
| Toast notifications | `useUiStore` (Zustand) | Global accessible live-region feedback |
| Committed event search & pagination | React Router `useSearchParams` | Shareable URLs, browser back/forward support |
| Search text draft (`name`, `venue`) | Local React state (`250ms` debounce) | Responsive typing without URL thrashing |
| Form field state | React Hook Form / local component state | Isolated validation & submission state |
| Fetched events & bookings | Feature page/dialog state | Authoritative server-synced snapshots refreshed after mutations |

## 5. Route Registry & Access Control

| Route | Guard | Page |
| :--- | :--- | :--- |
| `/` | `RootRedirect` | Redirects to `/login`, `/events`, or `/admin` |
| `/login`, `/register` | `GuestRoute` | `LoginPage`, `RegisterPage` |
| `/events`, `/events/:eventId` | `ProtectedRoute` + `CustomerLayout` | `EventsDiscoveryPage`, `EventDetailsPage` |
| `/bookings`, `/bookings/:bookingId` | `ProtectedRoute` + `CustomerLayout` | `MyBookingsPage`, `BookingDetailsPage` |
| `/admin`, `/admin/events`, `/admin/events/new`, `/admin/events/:eventId/edit`, `/admin/verify` | `AdminRoute` + `AdminLayout` | Admin console pages (`role === "admin"`) |
| `/forbidden` | Public | `ForbiddenPage` (preserves user session) |
| `*` | Public | `NotFoundPage` |

Frontend route guards govern navigation UX only; the FastAPI backend independently enforces JWT validation, `require_admin`, and booking ownership on every endpoint.
