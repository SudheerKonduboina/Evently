"""Public user response schemas excluding credential hashes."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserPublicResponse(BaseModel):
    """Non-sensitive representation of an authenticated user."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    email: str
    role: str
