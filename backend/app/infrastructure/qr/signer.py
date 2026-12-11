"""HMAC-SHA256 ticket verification token signing and constant-time validation."""

import base64
import hashlib
import hmac
from typing import Protocol
from uuid import UUID

from app.core.config import Settings

_MAX_TOKEN_LENGTH = 256


class TicketSigner(Protocol):
    """Protocol for generating and verifying signed ticket verification tokens."""

    def sign(self, booking_id: UUID) -> str: ...

    def verify(self, token: str) -> UUID | None: ...


class HmacTicketSigner:
    """Signs canonical version:booking_id payloads using HMAC-SHA256."""

    def __init__(self, *, settings: Settings) -> None:
        self._secret = settings.ticket_signing_secret.get_secret_value().encode("utf-8")
        self._version = settings.ticket_token_version

    def sign(self, booking_id: UUID) -> str:
        canonical = f"{self._version}:{booking_id}".encode()
        digest = hmac.new(self._secret, canonical, hashlib.sha256).digest()
        sig = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
        return f"{self._version}.{booking_id}.{sig}"

    def verify(self, token: str) -> UUID | None:
        if not token or len(token) > _MAX_TOKEN_LENGTH:
            return None
        parts = token.strip().split(".")
        if len(parts) != 3:
            return None
        version, booking_id_raw, provided_sig = parts
        if version != self._version:
            return None
        try:
            booking_id = UUID(booking_id_raw)
        except ValueError:
            return None
        if str(booking_id) != booking_id_raw:
            return None

        expected = self.sign(booking_id)
        if not hmac.compare_digest(token.strip(), expected):
            return None
        return booking_id
