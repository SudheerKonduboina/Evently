# ADR-002: Event Lifecycle, Soft Deletion & Inventory Concurrency Control

- **Status:** Accepted
- **Context:** Multiple concurrent users may book the last remaining seats, cancel bookings, or race with administrator seat additions, price edits, or event deletions.
- **Problem:** How do we guarantee the inventory invariant `total_capacity = seats_available + confirmed_tickets`, preserve historical booking totals, and protect history on deletion?
- **Options Considered:**
  1. Application-level read-then-write checks without locking.
  2. Redis distributed locks.
  3. PostgreSQL `READ COMMITTED` with unified pessimistic row-level locking (`SELECT ... FOR UPDATE`), consistent lock order (`Event → Booking`), `NUMERIC`/`Decimal` pricing, and soft-delete blocked on active bookings.
- **Decision:** Adopt Option 3. Normalize `event_code` (`strip().upper()`), compute `status` (`upcoming`/`sold_out`/`started`/`deleted`) dynamically from `seats_available`, `event_datetime`, and `deleted_at`, block `DELETE /api/events/{id}` with `409 EVENT_HAS_ACTIVE_BOOKINGS` when confirmed bookings exist, and enforce all inventory invariants in PostgreSQL `CHECK` constraints.
- **Consequences:**
  - *Benefits:* Zero external distributed lock infra; true ACID atomicity in PostgreSQL; historical booking `unit_price`/`total_price` remain immutable across price updates and cancellations; DB constraints act as final safety net.
  - *Drawbacks / Limitations:* Pessimistic locking serializes concurrent writes to the same popular event row (transactions must stay short—never running SMTP or PDF rendering inside locks).
- **Interview Explanation:** Because PostgreSQL already owns the authoritative inventory and booking rows, `SELECT ... FOR UPDATE` in a fixed lock order prevents overbooking and double cancellation atomically without introducing Redis synchronization drift.
