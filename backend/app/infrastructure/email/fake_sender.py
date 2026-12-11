"""Email message data model, sender protocol, and in-memory test sender."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class EmailMessageData:
    """Framework-independent email payload."""

    recipient: str
    subject: str
    html_body: str
    text_body: str


class EmailSender(Protocol):
    """Protocol for email delivery adapters."""

    def send(self, message: EmailMessageData) -> None: ...


class FakeEmailSender:
    """In-memory email capture adapter for automated tests."""

    def __init__(self) -> None:
        self.sent_messages: list[EmailMessageData] = []

    def send(self, message: EmailMessageData) -> None:
        self.sent_messages.append(message)
