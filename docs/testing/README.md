# Quality Assurance & Testing Evidence Hub (Part 7 — Section 7)

This directory serves as the reviewer index for automated verification, TDD evidence, database integrity audits, security tests, performance benchmarks, and user acceptance proof across **Evently**.

---

## 1. Consolidated Verification Reports

| Report | Scope & Key Verified Outcome |
| :--- | :--- |
| [final-qa-readiness-report.md](./final-qa-readiness-report.md) | Master quality dashboard (`CONDITIONALLY READY`), defect register (`DEF-001`..`DEF-004`), and 12 readiness gates |
| [master-test-strategy.md](./master-test-strategy.md) | Risk-based testing strategy, test double rules, and isolation boundaries |
| [backend-test-report.md](./backend-test-report.md) | **`124 / 124`** Pytest suite (`31.16s`, `0` skipped) · **Statements `98.02%`**, **Branches `90.05%`** via `scripts/check_coverage.py` |
| [frontend-test-report.md](./frontend-test-report.md) | **`83 / 83`** Vitest/RTL/MSW tests (`12` files, `31.37s`) · **Stmts `97.66%`**, **Branches `90.09%`**, **Funcs `94.19%`**, **Lines `97.66%`** |
| [integration-test-report.md](./integration-test-report.md) | Live FastAPI + PostgreSQL integration, Alembic schema, constraint & `Idempotency-Key` recovery proof |
| [e2e-test-report.md](./e2e-test-report.md) | Playwright **`5/5` Desktop Chromium** (`33.0s`), **`2/2` Mobile Chrome (`Live Customer`, `14.9s`)**, `0` Axe WCAG violations |
| [performance-and-reliability-report.md](../performance/performance-and-reliability-report.md) | PostgreSQL `EXPLAIN (ANALYZE, BUFFERS)` (`<0.16 ms`), `15`-worker load (`90/90`), `20`-thread storm (`10/10`), `pool_checked_out=0` |
| [threat-model-and-security-report.md](../security/threat-model-and-security-report.md) | OWASP Top 10 / API Security Top 10 controls, BOLA/BFLA tests, Ruff `S` rules |
| [requirements-traceability.md](./requirements-traceability.md) | Complete reconciliation across `FR-001`..`FR-024`, `BR-001`..`BR-016`, `ENH-001`..`ENH-012` |
| [known-limitations.md](./known-limitations.md) | Honest disclosures: Firefox/WebKit unexecuted, mutation testing unexecuted, Zod `4.x` advisory note |

---

## 2. Genuine TDD Evidence (`Red → Green → Refactor`)

Important defect fixes and behaviors followed genuine `Red → Green → Refactor` increments preserved cleanly in Git history without retroactive manipulation:

| Defect / Feature | Red Commit (`Failing Test`) | Green Commit (`Fix / Feature`) | Regression Suite Re-Verified |
| :--- | :--- | :--- | :--- |
| PostgreSQL `40P01`/`40001`/`55P03` deadlock & in-block UoW error translation | `bc4550f` (`tests/unit/test_database_schema.py`) | `6a3c6e6` (`unit_of_work.py`, `exceptions/domain.py`, `handlers.py`) | `test_postgres_concurrency.py` (`8/8` real `lock_timeout` + AB/BA deadlock tests) |
| All-whitespace password secret rejection (`15+` spaces) | `test_auth_security.py` whitespace test | `auth/schemas.py` & `auth.schemas.ts` `validate_non_blank_password` | `authPages.test.tsx`, `test_auth_api.py` |
| Chunked request streaming `413` envelope (`RequestSizeLimitMiddleware`) | `test_app_middleware_health.py` (`400 != 413` observed) | `e239431` (`_PayloadLimitExceeded` subclassing `StarletteHTTPException`) | Full `124/124` backend suite + `90.05%` branch gate |

*(Earlier feature modules implemented alongside tests during initial stage delivery also retain regression, boundary, and PostgreSQL integration assertions without fabricating backdated Red commits.)*

---

## 3. Automated User Acceptance & Risk Summary

- **Customer & Admin Acceptance:** End-to-end journeys (`UAT-AUTH-*`, `UAT-EVT-*`, `UAT-BKG-*`, `UAT-CAN-*`, `UAT-ADM-*`, `UAT-SUP-*`) execute automatically against live PostgreSQL `17.12` + FastAPI + React in `frontend/e2e/evently.spec.ts` (`5/5` Desktop Chromium, `2/2` Mobile Chrome customer flow) and `backend/tests/api/test_api_postgres_e2e.py`. *Disclosure: Independent external human acceptance testing was not performed outside developer execution.*
- **Key Residual Risks & Mitigations:**
  1. **Single-Worker In-Memory Rate Limiting:** Adequate for single-process local review; multi-worker deployment would require a shared backend store.
  2. **Best-Effort Post-Commit Notifications:** SMTP failures safely isolate inside `BackgroundTasks`, preserving committed bookings, though durable outbox delivery is outside local scope.
  3. **Mutation Testing (`mutmut`/`Stryker`) & Non-Chromium Browsers (`firefox`/`webkit`):** Marked **Not Executed** locally due to runtime overhead and uninstalled browser binaries; mitigated via independent `>= 90%` statement/branch gates and explicit negative boundary cases.
