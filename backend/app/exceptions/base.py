"""Framework-independent base exception for application and domain errors."""


class ApplicationError(Exception):
    """Base error carrying a stable machine code and safe public message."""

    code: str = "APPLICATION_ERROR"
    default_message: str = "The operation could not be completed."

    def __init__(self, message: str | None = None) -> None:
        self.public_message = message or self.default_message
        super().__init__(self.public_message)
