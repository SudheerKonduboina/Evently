# Application Screenshot Evidence Manifest

All screenshots in `docs/screenshots/` were captured from the live running React 19 + FastAPI + PostgreSQL local application using synthetic accounts and demonstration fixtures (zero production secrets, real user emails, JWTs, or usable private credentials).

| ID | File | Route & Role | Viewport | Verified Behavior Shown |
| :--- | :--- | :--- | :---: | :--- |
| `SCR-001` | [login.png](./login.png) | `/login` (Guest) | `1440×900` | Auth card, email/password labels, validation structure |
| `SCR-002` | [customer-events.png](./customer-events.png) | `/events` (Customer) | `1440×900` | Upcoming event grid, filters, INR pricing, sold-out/bookable states |
| `SCR-003` | [booking-dialog.png](./booking-dialog.png) | `/events` modal (Customer) | `1440×900` | Whole-number ticket selector, live estimate, booking confirmation dialog |
| `SCR-004` | [my-bookings.png](./my-bookings.png) | `/bookings` (Customer) | `1440×900` | Confirmed/cancelled history, historical total, PDF download & cancel controls |
| `SCR-005` | [admin-dashboard.png](./admin-dashboard.png) | `/admin` (Administrator) | `1440×900` | Admin sidebar navigation, active event inventory summary & quick actions |
| `SCR-006` | [mobile-events.png](./mobile-events.png) | `/events` (Customer) | `375×812` | Responsive mobile cards, collapsed nav toggle, `0 px` horizontal overflow |
| `TKT-001` | [ticket-BKG-5EYAN9NTYR.pdf](./ticket-BKG-5EYAN9NTYR.pdf) | `/api/bookings/{id}/ticket` (Customer) | `A4 PDF` | Sample generated ReportLab e-ticket for `Demo Verification` (`DEMO_11122026`) with cover photo & QR code |

> **Scope Note:** Screenshots document visual UI structure and responsive layout alignment only. Transactional atomicity, PostgreSQL row locking, RBAC isolation, and error recovery are verified independently via automated Pytest (`124/124`), Vitest (`83/83`), and Playwright E2E (`5/5` Chromium, `2/2` Mobile Customer) runs linked in [docs/testing/README.md](../testing/README.md).
