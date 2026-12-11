# ADR-004: Centralized Exception Handling, Structured Logging & Local Observability

- **Status:** Accepted
- **Context:** Failures can arise from schema validation, business rules, auth/authz, PostgreSQL constraints, or unexpected errors, and must be communicated safely to clients and operators.
- **Problem:** How do we standardize error contracts, protect against information disclosure, and enforce rate/size limits in a single-process local backend?
- **Options Considered:**
  1. Raise FastAPI `HTTPException` inside services and rely on default error payloads.
  2. Framework-independent `ApplicationError` hierarchy translated at the presentation boundary, `ContextVar` `X-Request-ID`, structured JSON logs with allowlisted fields, ASGI body-size guards, and bounded in-memory rate limiting.
- **Decision:** Adopt Option 2. Map domain exceptions via `ERROR_STATUS_MAP`, translate PostgreSQL SQLSTATE codes (`23505`, `23503`, `23514`, `40001`, `40P01`) safely, wrap the ASGI app with `CORSMiddleware` and request-size bounds, and expose `/api/health/live` and `/api/health/ready`.
- **Consequences:**
  - *Benefits:* Business services stay 100% decoupled from FastAPI; clients rely on stable `error.code` strings; raw tracebacks, SQL, passwords, and tokens never appear in responses or logs.
  - *Drawbacks / Limitations:* In-memory rate-limit counters are scoped to a single backend process and reset on restart (sufficient for local assessment; would move to a shared store if horizontally scaled).
- **Interview Explanation:** Separating domain exceptions from HTTP status mapping keeps services unit-testable without FastAPI while giving the frontend one deterministic error contract.
