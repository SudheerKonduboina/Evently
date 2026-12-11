"""Jinja2 email template renderer with StrictUndefined and HTML autoescaping."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

_TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "templates" / "emails"


class JinjaEmailTemplateRenderer:
    """Renders approved HTML and plain-text email templates safely."""

    def __init__(self, templates_dir: Path = _TEMPLATES_DIR) -> None:
        self._env = Environment(
            loader=FileSystemLoader(templates_dir),
            autoescape=select_autoescape(["html", "xml"]),
            undefined=StrictUndefined,
        )

    def render_welcome(
        self,
        *,
        customer_name: str,
        application_name: str,
        events_url: str,
    ) -> tuple[str, str]:
        context = {
            "subject": f"Welcome to {application_name}, {customer_name}!",
            "customer_name": customer_name,
            "application_name": application_name,
            "events_url": events_url,
        }
        html_body = self._env.get_template("welcome.html").render(**context)
        text_body = self._env.get_template("welcome.txt").render(**context)
        return html_body, text_body

    def render_booking_confirmation(
        self,
        *,
        customer_name: str,
        booking_reference: str,
        event_name: str,
        event_code: str,
        event_venue: str,
        event_datetime: datetime,
        tickets: int,
        unit_price: Decimal,
        total_price: Decimal,
        currency: str,
        bookings_url: str,
        application_name: str,
    ) -> tuple[str, str]:
        context = {
            "subject": f"Booking confirmed — {booking_reference}",
            "customer_name": customer_name,
            "booking_reference": booking_reference,
            "event_name": event_name,
            "event_code": event_code,
            "event_venue": event_venue,
            "event_datetime_formatted": event_datetime.strftime("%d %B %Y · %I:%M %p UTC"),
            "tickets": tickets,
            "unit_price_formatted": f"{unit_price:.2f}",
            "total_price_formatted": f"{total_price:.2f}",
            "currency": currency,
            "bookings_url": bookings_url,
            "application_name": application_name,
        }
        html_body = self._env.get_template("booking_confirmation.html").render(**context)
        text_body = self._env.get_template("booking_confirmation.txt").render(**context)
        return html_body, text_body
