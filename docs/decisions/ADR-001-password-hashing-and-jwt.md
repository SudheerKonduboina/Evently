# ADR-001: Password Hashing, JWT Access Tokens & Refresh Session Architecture

- **Status:** Accepted
- **Context:** The application requires secure registration, login, role-based access control (`user`, `admin`), and browser session continuity without storing sensitive credentials in client-accessible browser storage.
- **Problem:** How should credentials be hashed, sessions represented, and administrator accounts provisioned without introducing external IdPs or Redis?
- **Options Considered:**
  1. `Passlib` + `bcrypt` with JWT stored in `localStorage`.
  2. `pwdlib` + `Argon2id`, short-lived HS256 JWT in React memory, opaque hashed refresh tokens in PostgreSQL via `HttpOnly` cookies, and CLI-only admin provisioning.
  3. Asymmetric RS256 JWTs with Redis token blocklists.
- **Decision:** Adopt Option 2 (`pwdlib[argon2]`, `PyJWT` HS256 fixed allowlist, 15m memory-only access tokens, 7d/30d hashed refresh sessions with rotation & reuse family revocation, `HttpOnly; SameSite=Lax; Path=/api/auth` cookies + `Origin` CSRF validation, and `scripts/create_admin.py`).
- **Consequences:**
  - *Benefits:* Memory-hard password hashing (`Argon2id`); XSS cannot read refresh tokens; stolen rotated tokens revoke the session family; zero Redis/KMS overhead; public admin escalation prevented.
  - *Drawbacks / Limitations:* Access tokens remain valid for up to 15 minutes after logout; multi-tab simultaneous refresh requires single-flight coordination on the client; HS256 assumes a single backend trust boundary.
- **Interview Explanation:** Symmetric HS256 fits a modular monolith because the same FastAPI service signs and verifies tokens; keeping access tokens in memory and refresh tokens hashed in PostgreSQL balances XSS resistance with clean session revocation.
