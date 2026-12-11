"""PNG QR code image generator using the qrcode library."""

from io import BytesIO
from typing import Protocol

import qrcode
from qrcode.constants import ERROR_CORRECT_M


class TicketQrGenerator(Protocol):
    """Protocol for encoding verification payloads into PNG QR bytes."""

    def generate(self, payload: str) -> bytes: ...


class QrCodePngGenerator:
    """Generates high-contrast PNG QR codes with a four-module quiet zone."""

    def generate(self, payload: str) -> bytes:
        if not payload or not payload.strip():
            raise ValueError("QR payload must not be empty.")
        qr = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_M,
            box_size=8,
            border=4,
        )
        qr.add_data(payload)
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
