"""Post-commit email notification service isolating delivery errors from transactions."""

import logging
from datetime import datetime
from decimal import Decimal

from app.core.config import Settings
from app.infrastructure.email.fake_sender import EmailMessageData, EmailSender
from app.infrastructure.email.template_renderer import JinjaEmailTemplateRenderer

logger = logging.getLogger("app.notifications")


class NotificationService:
    """Coordinates post-commit welcome and booking confirmation emails."""

    def __init__(
        self,
        *,
        settings: Settings,
        sender: EmailSender,
        renderer: JinjaEmailTemplateRenderer,
    ) -> None:
        self._settings = settings
        self._sender = sender
        self._renderer = renderer

    def send_welcome_email(self, *, customer_name: str, recipient_email: str) -> None:
        if not self._settings.email_enabled:
            return
        try:
            events_url = f"{self._settings.frontend_base_url}/events"
            html_body, text_body = self._renderer.render_welcome(
                customer_name=customer_name,
                application_name=self._settings.app_name,
                events_url=events_url,
            )
            self._sender.send(
                EmailMessageData(
                    recipient=recipient_email,
                    subject=f"Welcome to {self._settings.app_name}, {customer_name}!",
                    html_body=html_body,
                    text_body=text_body,
                )
            )
        except Exception as exc:
            logger.error(
                "Welcome email delivery failed",
                extra={
                    "event": "EMAIL_DELIVERY_FAILED",
                    "exception_type": type(exc).__name__,
                },
            )

    def send_booking_confirmation(
        self,
        *,
        customer_name: str,
        recipient_email: str,
        booking_reference: str,
        event_name: str,
        event_code: str,
        event_venue: str,
        event_datetime: datetime,
        tickets: int,
        unit_price: Decimal,
        total_price: Decimal,
        currency: str,
    ) -> None:
        if not self._settings.email_enabled:
            return
        try:
            bookings_url = f"{self._settings.frontend_base_url}/bookings"
            html_body, text_body = self._renderer.render_booking_confirmation(
                customer_name=customer_name,
                booking_reference=booking_reference,
                event_name=event_name,
                event_code=event_code,
                event_venue=event_venue,
                event_datetime=event_datetime,
                tickets=tickets,
                unit_price=unit_price,
                total_price=total_price,
                currency=currency,
                bookings_url=bookings_url,
                application_name=self._settings.app_name,
            )
            self._sender.send(
                EmailMessageData(
                    recipient=recipient_email,
                    subject=f"Booking confirmed — {booking_reference}",
                    html_body=html_body,
                    text_body=text_body,
                )
            )
        except Exception as exc:
            logger.error(
                "Booking confirmation email delivery failed",
                extra={
                    "event": "EMAIL_DELIVERY_FAILED",
                    "exception_type": type(exc).__name__,
                },
            )
