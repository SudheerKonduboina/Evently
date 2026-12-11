"""Local development console email sender without external SMTP credentials."""

import logging

from app.infrastructure.email.fake_sender import EmailMessageData
from app.utils.sensitive_data import mask_email

logger = logging.getLogger("app.email")


class ConsoleEmailSender:
    """Logs email metadata safely in local development without sending externally."""

    def send(self, message: EmailMessageData) -> None:
        logger.info(
            "Console email simulated",
            extra={
                "event": "EMAIL_DELIVERY_SUCCEEDED",
                "outcome": mask_email(message.recipient),
                "reason": message.subject,
            },
        )
