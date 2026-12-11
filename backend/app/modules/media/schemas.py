"""Schemas for media upload and delivery responses."""

from uuid import UUID

from pydantic import BaseModel


class MediaUploadResponse(BaseModel):
    """Metadata returned after validating, optimizing, and storing an event image."""

    media_id: UUID
    image_url: str
    thumbnail_url: str
    width: int
    height: int
    content_type: str
    size_bytes: int
