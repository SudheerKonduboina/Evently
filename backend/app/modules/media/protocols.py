"""Media repository protocol."""

from typing import Protocol
from uuid import UUID

from app.modules.media.models import MediaAsset


class MediaRepositoryProtocol(Protocol):
    """Persistence contract for uploaded event media metadata."""

    def add(self, asset: MediaAsset) -> None: ...

    def get_by_id(self, media_id: UUID) -> MediaAsset | None: ...

    def is_referenced_by_active_event(self, media_id: UUID) -> bool: ...
