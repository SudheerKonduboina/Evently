# ADR-003: On-Demand Tickets, Local Media Storage & Post-Commit Email Delivery

- **Status:** Accepted
- **Context:** Beyond mandatory booking CRUD, the platform delivers downloadable PDF e-tickets with QR verification, administrator-uploaded event cover images, and welcome/confirmation emails.
- **Problem:** How should tickets, media, and emails be designed so they are secure, testable, and never jeopardize core booking transactions?
- **Options Considered:**
  1. Store pre-rendered PDFs on disk, save raw uploaded images directly, and send emails synchronously inside the booking transaction.
  2. On-demand ReportLab PDFs with HMAC-SHA256 QR tokens verified against PostgreSQL, Pillow-decoded WebP local storage, and post-commit best-effort `EmailSender` via FastAPI `BackgroundTasks`.
  3. Transactional outbox worker + S3 + Celery.
- **Decision:** Adopt Option 2. One PDF and one HMAC-SHA256 signed QR (`version.booking_id.signature`) per booking generated on-demand in memory; `media_assets` table + Pillow full-decode + EXIF strip + WebP cover/thumbnail stored atomically outside `app/`; Jinja2 HTML + plain-text emails dispatched post-commit via `EmailSender` (`console`, `smtp`, `fake`).
- **Consequences:**
  - *Benefits:* Zero S3/Celery/Redis complexity; SMTP or PDF failures can never roll back a confirmed booking; QR verification consults live PostgreSQL `Booking.status` so cancelled tickets fail verification immediately; Pillow re-encoding neutralizes disguised executables/SVG/EXIF leaks.
  - *Drawbacks / Limitations:* FastAPI `BackgroundTasks` are not crash-durable if the server exits mid-send; signed QR codes prevent tampering but cannot prevent screenshot copying without a separate check-in table; local filesystem writes require compensating cleanup + `scripts/cleanup_orphan_media.py`.
- **Interview Explanation:** Isolating external I/O and CPU rendering outside database transactions protects inventory lock duration and guarantees booking integrity even when SMTP or rendering fails.
