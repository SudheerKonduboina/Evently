"""Centralized domain enumerations and application-wide constants."""

from enum import Enum


class UserRole(str, Enum):
    """Authoritative role values enforced in database and authorization checks."""

    USER = "user"
    ADMIN = "admin"


class EventCategory(str, Enum):
    """Approved event categories synchronized between backend and frontend."""

    CONCERT = "concert"
    CONFERENCE = "conference"
    SPORTS = "sports"
    THEATRE = "theatre"
    WORKSHOP = "workshop"
    TECHNOLOGY = "technology"
    EDUCATION = "education"
    BUSINESS = "business"
    FESTIVAL = "festival"
    ENTERTAINMENT = "entertainment"
    OTHER = "other"


class BookingStatus(str, Enum):
    """Authoritative booking lifecycle statuses."""

    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class SortDirection(str, Enum):
    """Approved sorting directions for paginated queries."""

    ASC = "asc"
    DESC = "desc"


DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 12
MIN_PAGE_SIZE = 1
MAX_PAGE_SIZE = 100

MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128

MAX_EVENT_CODE_LENGTH = 50
MAX_EVENT_NAME_LENGTH = 150
MAX_EVENT_DESCRIPTION_LENGTH = 5000
MAX_EVENT_VENUE_LENGTH = 255

ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
UPLOAD_CHUNK_SIZE_BYTES = 64 * 1024
DEFAULT_REFRESH_COOKIE_NAME = "eventpass_refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"
