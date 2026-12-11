"""Unit tests for email templates, header injection protection, SMTP adapter, and isolation.

AI-assisted test specification reviewed against Part 3 Section 7.
"""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.infrastructure.email.fake_sender import FakeEmailSender
from app.infrastructure.email.message_builder import build_mime_message
from app.infrastructure.email.smtp_client import SmtpEmailSender
from app.infrastructure.email.template_renderer import JinjaEmailTemplateRenderer
from app.modules.notifications.service import NotificationService
from tests.factories.fakes import FakeClock, build_test_settings


@pytest.mark.unit
def test_welcome_and_booking_templates_escape_html_and_preserve_plain_text() -> None:
    settings = build_test_settings()
    renderer = JinjaEmailTemplateRenderer()
    clock = FakeClock()

    welcome_html, welcome_txt = renderer.render_welcome(
        customer_name="<script>alert('xss')</script>",
        application_name=settings.app_name,
        events_url=f"{settings.frontend_base_url}/events",
    )
    assert "<script>" not in welcome_html
    assert "&lt;script&gt;" in welcome_html
    assert "EventPass" in welcome_txt
    assert "http://localhost:5173/events" in welcome_txt

    conf_html, conf_txt = renderer.render_booking_confirmation(
        customer_name="Alice",
        booking_reference="BKG-8F2K9M4P7X",
        event_name="<b>Summit</b>",
        event_code="TECH-001",
        event_venue="Convention Centre",
        event_datetime=clock.now() + timedelta(days=5),
        tickets=2,
        unit_price=Decimal("1499.00"),
        total_price=Decimal("2998.00"),
        currency="INR",
        bookings_url=f"{settings.frontend_base_url}/bookings",
        application_name=settings.app_name,
    )
    assert "<b>Summit</b>" not in conf_html
    assert "BKG-8F2K9M4P7X" in conf_html
    assert "BKG-8F2K9M4P7X" in conf_txt
    assert "2998.00" in conf_txt


@pytest.mark.unit
def test_mime_builder_rejects_crlf_header_injection() -> None:
    with pytest.raises(ValueError):
        build_mime_message(
            from_address="no-reply@example.com",
            from_name="EventPass",
            recipient="victim@example.com\r\nBcc: attacker@example.com",
            subject="Welcome",
            html_body="<p>Hello</p>",
            text_body="Hello",
        )


@pytest.mark.unit
def test_notification_service_isolates_sender_failures() -> None:
    settings = build_test_settings(email_enabled=True, email_backend="fake")
    fake_sender = FakeEmailSender()
    renderer = JinjaEmailTemplateRenderer()
    service = NotificationService(settings=settings, sender=fake_sender, renderer=renderer)

    service.send_welcome_email(customer_name="Alice", recipient_email="alice@example.com")
    assert len(fake_sender.sent_messages) == 1
    assert fake_sender.sent_messages[0].recipient == "alice@example.com"

    failing_sender = MagicMock()
    failing_sender.send.side_effect = OSError("SMTP server down")
    resilient_service = NotificationService(
        settings=settings,
        sender=failing_sender,
        renderer=renderer,
    )
    # Must swallow failure safely without raising
    resilient_service.send_welcome_email(
        customer_name="Alice",
        recipient_email="alice@example.com",
    )


@pytest.mark.unit
def test_smtp_email_sender_uses_starttls_and_timeout() -> None:
    settings = build_test_settings(
        email_enabled=True,
        email_backend="smtp",
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_security="starttls",
        smtp_username="sender@example.com",
        smtp_password="app-password",
    )
    sender = SmtpEmailSender(settings=settings)
    fake_sender = FakeEmailSender()
    renderer = JinjaEmailTemplateRenderer()
    NotificationService(
        settings=settings, sender=fake_sender, renderer=renderer
    ).send_welcome_email(
        customer_name="Bob",
        recipient_email="bob@example.com",
    )
    msg = fake_sender.sent_messages[0]

    with patch("app.infrastructure.email.smtp_client.smtplib.SMTP") as mock_smtp_cls:
        smtp_instance = mock_smtp_cls.return_value.__enter__.return_value
        sender.send(msg)
        mock_smtp_cls.assert_called_once_with(
            host="smtp.gmail.com",
            port=587,
            timeout=settings.smtp_timeout_seconds,
        )
        smtp_instance.starttls.assert_called_once()
        smtp_instance.login.assert_called_once_with("sender@example.com", "app-password")
        smtp_instance.send_message.assert_called_once()


@pytest.mark.unit
def test_notification_service_skips_dispatch_when_email_disabled() -> None:
    settings = build_test_settings(email_enabled=False, email_backend="fake")
    fake_sender = FakeEmailSender()
    service = NotificationService(
        settings=settings,
        sender=fake_sender,
        renderer=JinjaEmailTemplateRenderer(),
    )

    service.send_welcome_email(customer_name="Alex", recipient_email="alex@example.com")
    service.send_booking_confirmation(
        customer_name="Alex",
        recipient_email="alex@example.com",
        booking_reference="BKG-DISABLED01",
        event_name="Summit",
        event_code="SUM-01",
        event_venue="Hall",
        event_datetime=FakeClock().now() + timedelta(days=2),
        tickets=1,
        unit_price=Decimal("500.00"),
        total_price=Decimal("500.00"),
        currency="INR",
    )
    assert len(fake_sender.sent_messages) == 0


@pytest.mark.unit
def test_smtp_email_sender_supports_ssl_and_plain_local_modes() -> None:
    ssl_settings = build_test_settings(
        email_enabled=True,
        email_backend="smtp",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        smtp_security="ssl",
        smtp_username="sender@example.com",
        smtp_password="app-password",
    )
    plain_settings = build_test_settings(
        email_enabled=True,
        email_backend="smtp",
        smtp_host="127.0.0.1",
        smtp_port=1025,
        smtp_security="none",
        smtp_username="",
        smtp_password="",
    )
    fake_sender = FakeEmailSender()
    NotificationService(
        settings=ssl_settings, sender=fake_sender, renderer=JinjaEmailTemplateRenderer()
    ).send_welcome_email(customer_name="Cara", recipient_email="cara@example.com")
    msg = fake_sender.sent_messages[0]

    with patch("app.infrastructure.email.smtp_client.smtplib.SMTP_SSL") as mock_ssl_cls:
        ssl_instance = mock_ssl_cls.return_value.__enter__.return_value
        SmtpEmailSender(settings=ssl_settings).send(msg)
        ssl_instance.login.assert_called_once_with("sender@example.com", "app-password")
        ssl_instance.send_message.assert_called_once()

    with patch("app.infrastructure.email.smtp_client.smtplib.SMTP") as mock_plain_cls:
        plain_instance = mock_plain_cls.return_value.__enter__.return_value
        SmtpEmailSender(settings=plain_settings).send(msg)
        plain_instance.starttls.assert_not_called()
        plain_instance.login.assert_not_called()
        plain_instance.send_message.assert_called_once()
