"""Centralized FastAPI exception handlers translating errors into HTTP responses."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import request_id_context
from app.exceptions.base import ApplicationError
from app.schemas.errors import ErrorDetail, create_error_response

logger = logging.getLogger("app.exceptions")

ERROR_STATUS_MAP: dict[str, int] = {
    "BAD_REQUEST": 400,
    "AUTHENTICATION_REQUIRED": 401,
    "INVALID_CREDENTIALS": 401,
    "TOKEN_EXPIRED": 401,
    "INVALID_TOKEN": 401,
    "FORBIDDEN": 403,
    "EVENT_NOT_FOUND": 404,
    "BOOKING_NOT_FOUND": 404,
    "MEDIA_NOT_FOUND": 404,
    "EMAIL_ALREADY_EXISTS": 409,
    "EVENT_CODE_ALREADY_EXISTS": 409,
    "EVENT_ALREADY_STARTED": 409,
    "EVENT_HAS_ACTIVE_BOOKINGS": 409,
    "INSUFFICIENT_SEATS": 409,
    "BOOKING_ALREADY_CANCELLED": 409,
    "CANCELLATION_NOT_ALLOWED": 409,
    "TICKET_NOT_AVAILABLE": 409,
    "IDEMPOTENCY_CONFLICT": 409,
    "CONCURRENCY_CONFLICT": 409,
    "FILE_TOO_LARGE": 413,
    "UNSUPPORTED_IMAGE_FORMAT": 415,
    "REQUEST_VALIDATION_FAILED": 422,
    "RATE_LIMIT_EXCEEDED": 429,
    "TICKET_GENERATION_FAILED": 500,
    "MEDIA_STORAGE_FAILED": 500,
    "DATABASE_UNAVAILABLE": 503,
}

_HTTP_STATUS_CODE_MAP: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "AUTHENTICATION_REQUIRED",
    403: "FORBIDDEN",
    404: "RESOURCE_NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    413: "FILE_TOO_LARGE",
    415: "UNSUPPORTED_IMAGE_FORMAT",
    422: "REQUEST_VALIDATION_FAILED",
    429: "RATE_LIMIT_EXCEEDED",
    503: "SERVICE_UNAVAILABLE",
}


def _extract_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None) or request_id_context.get()


def _attach_request_id_header(
    headers: dict[str, str] | None,
    request_id: str | None,
) -> dict[str, str] | None:
    merged = dict(headers) if headers else {}
    if request_id and "X-Request-ID" not in merged:
        merged["X-Request-ID"] = request_id
    return merged or None


async def application_error_handler(
    request: Request,
    exc: ApplicationError,
) -> object:
    """Translate domain and infrastructure errors without leaking internals."""
    status_code = ERROR_STATUS_MAP.get(exc.code, 500)
    request_id = _extract_request_id(request)
    message = "The operation could not be completed." if status_code == 500 else exc.public_message
    headers: dict[str, str] | None = None
    if status_code == 401:
        headers = {"WWW-Authenticate": "Bearer"}
    headers = _attach_request_id_header(headers, request_id)
    return create_error_response(
        status_code=status_code,
        code=exc.code,
        message=message,
        request_id=request_id,
        headers=headers,
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> object:
    """Format Pydantic request validation failures using allowlisted fields only."""
    request_id = _extract_request_id(request)
    details: list[ErrorDetail] = []
    for err in exc.errors():
        loc_parts = [
            str(part) for part in err.get("loc", ()) if part not in {"body", "query", "path"}
        ]
        field_name = ".".join(loc_parts) if loc_parts else None
        raw_message = str(err.get("msg", "Invalid value."))
        # Strip Pydantic's "Value error, " prefix while never echoing input values.
        clean_message = raw_message.removeprefix("Value error, ")
        details.append(
            ErrorDetail(
                field=field_name,
                message=clean_message,
                code=str(err.get("type", "validation_error")).upper(),
            )
        )
    return create_error_response(
        status_code=422,
        code="REQUEST_VALIDATION_FAILED",
        message="Please correct the highlighted fields.",
        request_id=request_id,
        details=details,
        headers=_attach_request_id_header(None, request_id),
    )


async def http_error_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> object:
    """Translate Starlette/FastAPI HTTP exceptions while preserving challenge headers."""
    request_id = _extract_request_id(request)
    code = _HTTP_STATUS_CODE_MAP.get(exc.status_code, "BAD_REQUEST")
    safe_message = (
        exc.detail if isinstance(exc.detail, str) and exc.status_code < 500 else "Request failed."
    )
    headers = _attach_request_id_header(dict(exc.headers or {}), request_id)
    return create_error_response(
        status_code=exc.status_code,
        code=code,
        message=safe_message,
        request_id=request_id,
        headers=headers,
    )


async def unexpected_error_handler(
    request: Request,
    exc: Exception,
) -> object:
    """Catch unhandled errors safely, logging only exception type and request_id."""
    request_id = _extract_request_id(request)
    logger.error(
        "Unexpected application failure",
        extra={
            "event": "UNHANDLED_EXCEPTION",
            "request_id": request_id,
            "exception_type": type(exc).__name__,
        },
    )
    return create_error_response(
        status_code=500,
        code="INTERNAL_SERVER_ERROR",
        message="Something went wrong. Please try again.",
        request_id=request_id,
        headers=_attach_request_id_header(None, request_id),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized exception handlers to the FastAPI application."""
    app.add_exception_handler(ApplicationError, application_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
