# Application Security Architecture, Threat Model & Verification Report (Part 6 — Section 8)

**Audit Date:** 2026-12-11  
**Standards Referenced:** **OWASP Top 10 (2021)** & **OWASP API Security Top 10 (2023)**  
**Scope:** Local Evently FastAPI + PostgreSQL + React/Vite assessment implementation (exclusively synthetic test data and isolated test DB `event_booking_test`). These checks verify implemented local controls and automated regression evidence; they do not represent external third-party penetration testing or formal compliance certification.

---

## 1. Trust Boundaries & Trust Model

```text
Untrusted Browser (React SPA + Zustand memory-only JWT)
   │  HTTP + Bearer JWT + SameSite=Lax HttpOnly Refresh Cookie
   ▼
FastAPI Edge Middleware (RequestSizeLimit, SecurityHeaders, CORS Allowlist, RequestContext)
   │  Pydantic v2 extra="forbid" Schemas + get_current_user / require_admin
   ▼
Application Services (AuthService, EventService, BookingService, MediaService, TicketService)
   │  SqlAlchemyUnitOfWork (PostgreSQL SQLSTATE translation, SELECT ... FOR UPDATE)
   ▼
PostgreSQL 17.12 (CHECK, UNIQUE, ON DELETE RESTRICT) + Local Media Storage + ReportLab / SMTP
```

**Authoritative Trust Invariants:** Client-supplied user IDs, roles (`X-Role`, `X-User-Role`), ticket prices, booking statuses, booking totals, inventory arithmetic, uploaded MIME declarations, and filenames are **never trusted**; all identity, pricing, inventory, ownership, and magic-byte validation execute server-side.

---

## 2. STRIDE Threat Model & Risk Register

| Risk ID | STRIDE Category | Asset & Threat | Implemented Control | Verification Evidence | Residual Risk |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SEC-01** | **Spoofing** (API2) | Forged/`alg=none`/expired JWT or revoked refresh replay | `PyJWT` strict algorithm allowlist (`HS256`), `iss`/`aud`/`exp` checks, inactive user rejection, refresh token SHA-256 hashing & reuse family revocation | `test_owasp_jwt_hardening_alg_none_tampering_and_inactive_accounts`, `test_auth_api.py` | Local single signing secret rotation requires restart |
| **SEC-02** | **Tampering / EoP** (API1/API5) | Customer accesses Admin APIs or cancels/reads another user's booking (IDOR/BOLA) | `require_admin` RBAC dependency across all 8 Admin endpoints; `get_by_id_and_owner(id, current_user.id)` enforced even against Admins -> uniform `404` | `test_owasp_bola_and_bfla_enforce_ownership_even_against_admins`, Playwright dual-context checks | — |
| **SEC-03** | **Tampering** (API3) | Mass assignment (`role: "admin"`, `unit_price: 0.01`, `total_capacity: 9999`) | Pydantic `ConfigDict(extra="forbid")` on request schemas (`422`), server-computed `unit_price`/`total_price` | `test_owasp_mass_assignment_malicious_uploads_sqli_and_headers`, `test_bookings_api.py` | — |
| **SEC-04** | **Information Disclosure** (A05/A09) | Error/log leakage of passwords, JWTs, or SQL tracebacks; user enumeration | `mask_email` + structured JSON formatter, constant-time dummy Argon2 verify on unknown emails, SQLSTATE translation cleanly hiding internal SQL | `test_exceptions_and_logging.py`, `test_app_middleware_health.py`, `test_owasp_security_controls.py` | Runtime `assert` statements removed (`S101` = 0) |
| **SEC-05** | **Tampering / XSS** (A03/A08) | Malicious SVG/HTML uploads masquerading as PNG; SQLi in search; DOM XSS; open redirects | Pillow magic-byte + decode verification + lossless WebP re-encoding (`415` reject); bound-parameter ORM queries + LIKE escaping; React text interpolation + `sanitizeReturnPath` | `test_owasp_mass_assignment_malicious_uploads_sqli_and_headers`, Vitest XSS/open-redirect specs | Legacy `zod <4.6.6` advisory (`GHSA-mrhx-c7xc-m3w5`) deferred until Zod v4 migration |
| **SEC-06** | **Denial of Service** (API4) | Brute-force auth, oversized payloads, lock contention stalls | `RequestSizeLimitMiddleware` streaming limit (`413`), sliding-window `InMemoryRateLimiter` (`429 Retry-After`), bounded DB pool & PostgreSQL `FOR UPDATE` + `409 ConcurrencyConflictError` | `test_auth_api.py`, `test_app_middleware_health.py`, `test_postgres_concurrency.py` | `InMemoryRateLimiter` is per-process (multi-worker scaling needs Redis) |

---

## 3. OWASP Coverage Mapping

- **OWASP Top 10 (2021):**
  - **A01 Broken Access Control:** Verified via BOLA/BFLA tests across all 8 admin routes, customer booking isolation, admin non-owner cancellation `404`, and unpublished media `404` ACL.
  - **A02 Cryptographic Failures:** Argon2id (`pwdlib`) password hashing, HMAC-SHA256 QR signatures (`HmacTicketSigner`), SHA-256 hashed refresh tokens, memory-only frontend JWT (`localStorage`/`sessionStorage` verified empty), bundle secret scan (`0` hits).
  - **A03 Injection:** Parameterized SQLAlchemy ORM + LIKE wildcard (`%`, `_`, `\`) escaping verified against SQLi payloads; Jinja2 HTML autoescaping + header CRLF prevention verified on email notifications; React JSX text rendering verified against `<img src=x onerror=...>` & `<script>` payloads.
  - **A05 Security Misconfiguration:** Strict CORS origin allowlist (`CORSMiddleware`), CSRF `Origin`/`Referer` check on cookie `/refresh` & `/logout`, response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`), runtime `assert` elimination (`ruff check --select S app` clean).
  - **A06 Vulnerable Components:** `npm audit --omit=dev` reports `1` high advisory (`zod <4.6.6`, `GHSA-mrhx-c7xc-m3w5` requiring breaking Zod v4 major upgrade — explicitly documented and tracked).
  - **A07 Identification & Authentication Failures:** `15`-char non-blank password enforcement, generic `INVALID_CREDENTIALS` parity, inactive-account JWT rejection, single-use refresh token rotation + reuse revocation.
- **OWASP API Security Top 10 (2023):** API1 (BOLA), API2 (Broken Auth), API3 (Broken Object Property Auth / Mass Assignment), API4 (Unrestricted Resource Consumption / Size & Rate limits), API5 (BFLA), API6 (Unrestricted Access to Sensitive Business Flows — PostgreSQL row locking & idempotency).

---

## 4. Security Verification Evidence

- **Backend Static Security Analysis:** `ruff check --select S app` (`All checks passed!`, `0` issues — resolved both `S101` bare assertions in `app/modules/auth/service.py` and `app/modules/bookings/router.py`).
- **Backend Automated Security Tests (`backend/tests/security/` + `tests/api/` + `tests/unit/`):** All **`112 / 112`** backend tests passing with `0` failures and **`94.92%`** combined statement/branch coverage.
- **Frontend Security & XSS/Open-Redirect Tests:** All **`83 / 83`** Vitest tests passing (including Bearer origin restriction, `sanitizeReturnPath` blocking `https://`, `//`, `\\`, `javascript:`, XSS payload text rendering, and `0` secrets in compiled `dist/assets/*.js`).
