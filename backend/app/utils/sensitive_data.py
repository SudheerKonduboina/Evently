"""Helpers for masking or sanitizing sensitive data prior to logging."""


def mask_email(email: str) -> str:
    """Mask the local part of an email address while preserving domain context."""
    local, separator, domain = email.strip().partition("@")
    if not separator or not local or not domain:
        return "[REDACTED]"
    return f"{local[0]}***@{domain}"
