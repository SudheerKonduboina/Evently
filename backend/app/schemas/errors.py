"""Standardized API error response schemas and factory."""

from typing import Literal

from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Field-level or contextual validation error detail."""

    field: str | None = None
    message: str
    code: str | None = None


class ErrorInformation(BaseModel):
    """Machine-readable error code, safe message, details, and correlation ID."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Standardized API error envelope returned on all JSON failures."""

    success: Literal[False] = False
    error: ErrorInformation


def create_error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str | None = None,
    details: list[ErrorDetail] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a consistent JSON error response without leaking internals."""
    payload = ErrorResponse(
        error=ErrorInformation(
            code=code,
            message=message,
            details=details or [],
            request_id=request_id,
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(mode="json"),
        headers=headers,
    )
