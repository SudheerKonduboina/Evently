"""Standard-library SMTP email adapter supporting none, starttls, and ssl modes."""

import smtplib
import ssl

from app.core.config import Settings
from app.infrastructure.email.fake_sender import EmailMessageData
from app.infrastructure.email.message_builder import build_mime_message


class SmtpEmailSender:
    """Delivers MIME emails via configured SMTP server with timeouts and TLS validation."""

    def __init__(self, *, settings: Settings) -> None:
        self._settings = settings

    def send(self, message: EmailMessageData) -> None:
        mime_msg = build_mime_message(
            from_address=str(self._settings.email_from_address),
            from_name=self._settings.email_from_name,
            recipient=message.recipient,
            subject=message.subject,
            html_body=message.html_body,
            text_body=message.text_body,
        )

        host = self._settings.smtp_host
        port = self._settings.smtp_port
        timeout = self._settings.smtp_timeout_seconds
        security = self._settings.smtp_security
        username = self._settings.smtp_username.strip()
        password = (
            self._settings.smtp_password.get_secret_value() if self._settings.smtp_password else ""
        )

        if security == "ssl":
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                host=host,
                port=port,
                timeout=timeout,
                context=context,
            ) as smtp:
                if username and password:
                    smtp.login(username, password)
                smtp.send_message(mime_msg)
            return

        with smtplib.SMTP(host=host, port=port, timeout=timeout) as smtp:
            smtp.ehlo()
            if security == "starttls":
                context = ssl.create_default_context()
                smtp.starttls(context=context)
                smtp.ehlo()
            if username and password:
                smtp.login(username, password)
            smtp.send_message(mime_msg)
