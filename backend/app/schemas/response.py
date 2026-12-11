"""Standardized API success response envelope and pagination metadata."""

from typing import Literal

from pydantic import BaseModel


class PaginationMeta(BaseModel):
    """Offset pagination metadata returned on collection endpoints."""

    page: int
    page_size: int
    total_items: int
    total_pages: int


class SuccessResponse[TData](BaseModel):
    """Standardized API success envelope."""

    success: Literal[True] = True
    message: str | None = None
    data: TData
    meta: PaginationMeta | None = None
