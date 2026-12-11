"""MIME message builder with strict header-injection rejection."""

from email.message import EmailMessage
from email.utils import formataddr


def _reject_crlf(value: str, field_name: str) -> str:
    if "\r" in value or "\n" in value or "\x00" in value:
        raise ValueError(f"Unsafe control characters detected in email {field_name}.")
    return value


def build_mime_message(
    *,
    from_address: str,
    from_name: str,
    recipient: str,
    subject: str,
    html_body: str,
    text_body: str,
) -> EmailMessage:
    """Construct a multipart/alternative MIME EmailMessage safely."""
    safe_from_addr = _reject_crlf(from_address.strip(), "from_address")
    safe_from_name = _reject_crlf(from_name.strip(), "from_name")
    safe_recipient = _reject_crlf(recipient.strip(), "recipient")
    safe_subject = _reject_crlf(subject.strip(), "subject")

    msg = EmailMessage()
    msg["Subject"] = safe_subject
    msg["From"] = formataddr((safe_from_name, safe_from_addr))
    msg["To"] = safe_recipient
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg
