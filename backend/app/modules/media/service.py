"""Application service coordinating image processing, atomic storage, and DB records."""

import logging
from collections.abc import Callable
from uuid import UUID, uuid4

from app.core.config import Settings
from app.core.request_context import Clock
from app.database.unit_of_work import UnitOfWork
from app.exceptions.domain import FileTooLargeError, MediaNotFoundError, MediaStorageError
from app.infrastructure.images.pillow_processor import ImageProcessor
from app.infrastructure.storage.local_storage import MediaStorage
from app.modules.media.models import MediaAsset
from app.modules.media.protocols import MediaRepositoryProtocol

logger = logging.getLogger("app.media")


class MediaService:
    """Validates, optimizes, stores, and retrieves event cover media."""

    def __init__(
        self,
        *,
        unit_of_work_factory: Callable[[], UnitOfWork],
        media_repository: MediaRepositoryProtocol,
        storage: MediaStorage,
        image_processor: ImageProcessor,
        clock: Clock,
        settings: Settings,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._media_repo = media_repository
        self._storage = storage
        self._processor = image_processor
        self._clock = clock
        self._settings = settings

    def upload_event_image(self, *, admin_id: UUID, raw_bytes: bytes) -> MediaAsset:
        if len(raw_bytes) > self._settings.media_max_upload_bytes:
            raise FileTooLargeError("The selected image exceeds the maximum upload size limit.")

        processed = self._processor.process(raw_bytes)
        media_id = uuid4()
        cover_key = f"events/{media_id}/cover.webp"
        thumb_key = f"events/{media_id}/thumbnail.webp"

        try:
            self._storage.save(cover_key, processed.cover_bytes)
            self._storage.save(thumb_key, processed.thumbnail_bytes)
        except OSError as exc:
            self._storage.delete(cover_key)
            self._storage.delete(thumb_key)
            raise MediaStorageError() from exc

        asset = MediaAsset(
            id=media_id,
            cover_storage_key=cover_key,
            thumbnail_storage_key=thumb_key,
            content_type=processed.content_type,
            size_bytes=len(processed.cover_bytes),
            width=processed.cover_width,
            height=processed.cover_height,
            uploaded_by=admin_id,
            created_at=self._clock.now(),
        )

        try:
            with self._uow_factory():
                self._media_repo.add(asset)
        except Exception:
            # Compensate filesystem writes if database persistence fails.
            self._storage.delete(cover_key)
            self._storage.delete(thumb_key)
            raise

        logger.info(
            "Event media uploaded",
            extra={
                "event": "MEDIA_UPLOAD_COMPLETED",
                "user_id": str(admin_id),
                "media_id": str(media_id),
            },
        )
        return asset

    def get_media_bytes(
        self,
        *,
        media_id: UUID,
        variant: str,
        is_admin: bool,
    ) -> tuple[bytes, str, bool]:
        """Return (image_bytes, content_type, is_publicly_cacheable)."""
        if variant not in {"cover", "thumbnail"}:
            raise MediaNotFoundError()

        asset = self._media_repo.get_by_id(media_id)
        if asset is None:
            raise MediaNotFoundError()

        is_published = self._media_repo.is_referenced_by_active_event(media_id)
        if not is_published and not is_admin:
            raise MediaNotFoundError()

        key = asset.cover_storage_key if variant == "cover" else asset.thumbnail_storage_key
        if not self._storage.exists(key):
            raise MediaNotFoundError()

        return self._storage.read(key), asset.content_type, is_published
