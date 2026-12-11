"""Domain, authentication, authorization, and infrastructure exceptions."""

from app.exceptions.base import ApplicationError


class BadRequestError(ApplicationError):
    code = "BAD_REQUEST"
    default_message = "The request could not be processed."


class AuthenticationRequiredError(ApplicationError):
    code = "AUTHENTICATION_REQUIRED"
    default_message = "Please sign in to continue."


class InvalidCredentialsError(ApplicationError):
    code = "INVALID_CREDENTIALS"
    default_message = "Invalid email or password."


class TokenExpiredError(ApplicationError):
    code = "TOKEN_EXPIRED"
    default_message = "Your authentication session has expired."


class InvalidTokenError(ApplicationError):
    code = "INVALID_TOKEN"
    default_message = "Your authentication session is invalid."


class PermissionDeniedError(ApplicationError):
    code = "FORBIDDEN"
    default_message = "You do not have permission to perform this action."


class EmailAlreadyExistsError(ApplicationError):
    code = "EMAIL_ALREADY_EXISTS"
    default_message = "An account with this email address already exists."


class EventNotFoundError(ApplicationError):
    code = "EVENT_NOT_FOUND"
    default_message = "The requested event was not found."


class DuplicateEventCodeError(ApplicationError):
    code = "EVENT_CODE_ALREADY_EXISTS"
    default_message = "An event with this event code already exists."


class EventAlreadyStartedError(ApplicationError):
    code = "EVENT_ALREADY_STARTED"
    default_message = "This event has already started."


class EventHasActiveBookingsError(ApplicationError):
    code = "EVENT_HAS_ACTIVE_BOOKINGS"
    default_message = "This event cannot be deleted while confirmed bookings exist."


class InsufficientSeatsError(ApplicationError):
    code = "INSUFFICIENT_SEATS"
    default_message = "The requested number of tickets exceeds available seats."


class BookingNotFoundError(ApplicationError):
    code = "BOOKING_NOT_FOUND"
    default_message = "The requested booking was not found."


class BookingAlreadyCancelledError(ApplicationError):
    code = "BOOKING_ALREADY_CANCELLED"
    default_message = "This booking has already been cancelled."


class CancellationNotAllowedError(ApplicationError):
    code = "CANCELLATION_NOT_ALLOWED"
    default_message = "This booking can no longer be cancelled."


class TicketNotAvailableError(ApplicationError):
    code = "TICKET_NOT_AVAILABLE"
    default_message = "Tickets are not available for cancelled bookings."


class IdempotencyConflictError(ApplicationError):
    code = "IDEMPOTENCY_CONFLICT"
    default_message = "This idempotency key was already used with a different request."


class ConcurrencyConflictError(ApplicationError):
    code = "CONCURRENCY_CONFLICT"
    default_message = "The request conflicted with a concurrent update. Please try again."


class MediaNotFoundError(ApplicationError):
    code = "MEDIA_NOT_FOUND"
    default_message = "The requested media asset was not found."


class FileTooLargeError(ApplicationError):
    code = "FILE_TOO_LARGE"
    default_message = "The uploaded payload exceeds the maximum permitted size."


class UnsupportedImageFormatError(ApplicationError):
    code = "UNSUPPORTED_IMAGE_FORMAT"
    default_message = "Only JPEG, PNG, and WebP images are supported."


class ValidationDomainError(ApplicationError):
    code = "REQUEST_VALIDATION_FAILED"
    default_message = "Please correct the highlighted fields."


class RateLimitExceededError(ApplicationError):
    code = "RATE_LIMIT_EXCEEDED"
    default_message = "Too many requests. Please try again later."


class TicketGenerationError(ApplicationError):
    code = "TICKET_GENERATION_FAILED"
    default_message = "Your ticket could not be generated."


class MediaStorageError(ApplicationError):
    code = "MEDIA_STORAGE_FAILED"
    default_message = "The image could not be stored."


class DatabaseUnavailableError(ApplicationError):
    code = "DATABASE_UNAVAILABLE"
    default_message = "The service is temporarily unavailable."
