"""Unit tests for Pillow image validation/processing, local storage, and orphan cleanup.

AI-assisted test specification reviewed against Part 3 Section 8.
"""

from datetime import timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from app.exceptions.domain import (
    FileTooLargeError,
    MediaNotFoundError,
    UnsupportedImageFormatError,
    ValidationDomainError,
)
from app.infrastructure.images.pillow_processor import PillowImageProcessor
from app.infrastructure.storage.local_storage import InvalidStoragePathError, LocalMediaStorage
from app.modules.media.models import MediaAsset
from app.modules.media.service import MediaService
from scripts.cleanup_orphan_media import cleanup_orphan_media
from tests.factories.fakes import (
    FakeClock,
    FakeMediaRepository,
    FakeUnitOfWork,
    build_test_settings,
)


def _make_image_bytes(
    *,
    fmt: str = "JPEG",
    size: tuple[int, int] = (3200, 1800),
    mode: str = "RGB",
    with_exif: bool = False,
) -> bytes:
    buf = BytesIO()
    img = Image.new(mode=mode, size=size, color=(37, 99, 235))
    if with_exif and fmt == "JPEG":
        exif = img.getexif()
        exif[0x010F] = "TestCameraMaker"
        img.save(buf, format=fmt, exif=exif)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.mark.unit
def test_pillow_processor_validates_optimizes_preserves_ratio_and_strips_exif() -> None:
    settings = build_test_settings()
    processor = PillowImageProcessor(settings=settings)

    jpeg_bytes = _make_image_bytes(fmt="JPEG", size=(3200, 1800), with_exif=True)
    processed = processor.process(jpeg_bytes)

    assert processed.content_type == "image/webp"
    assert processed.cover_width == 1600
    assert processed.cover_height == 900
    assert processed.thumbnail_width == 480
    assert processed.thumbnail_height == 270

    with Image.open(BytesIO(processed.cover_bytes)) as cover_img:
        assert cover_img.format == "WEBP"
        assert len(cover_img.getexif()) == 0

    # Small image must not be upscaled
    small_png = _make_image_bytes(fmt="PNG", size=(200, 100), mode="RGBA")
    small_processed = processor.process(small_png)
    assert small_processed.cover_width == 200
    assert small_processed.cover_height == 100


@pytest.mark.unit
def test_pillow_processor_rejects_disguised_html_svg_gif_corrupted_and_oversized() -> None:
    settings = build_test_settings(media_max_width=500, media_max_height=500)
    processor = PillowImageProcessor(settings=settings)

    with pytest.raises(UnsupportedImageFormatError):
        processor.process(b"<html><body>Not an image</body></html>")

    with pytest.raises(UnsupportedImageFormatError):
        processor.process(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")

    gif_bytes = _make_image_bytes(fmt="GIF", size=(100, 100))
    with pytest.raises(UnsupportedImageFormatError):
        processor.process(gif_bytes)

    large_dim_jpeg = _make_image_bytes(fmt="JPEG", size=(600, 100))
    with pytest.raises(ValidationDomainError):
        processor.process(large_dim_jpeg)

    valid_png = bytearray(_make_image_bytes(fmt="PNG", size=(16, 16)))
    idat_idx = valid_png.index(b"IDAT")
    valid_png[idat_idx + 6] ^= 0xFF
    with pytest.raises(ValidationDomainError):
        processor.process(bytes(valid_png))


@pytest.mark.unit
def test_local_media_storage_prevents_traversal_and_writes_atomically(tmp_path: Path) -> None:
    storage = LocalMediaStorage(tmp_path)
    storage.save("events/abc/cover.webp", b"webp-content")
    assert storage.exists("events/abc/cover.webp") is True
    assert storage.read("events/abc/cover.webp") == b"webp-content"

    storage.delete("events/abc/cover.webp")
    storage.delete("events/abc/cover.webp")  # Idempotent delete
    assert storage.exists("events/abc/cover.webp") is False

    for bad_key in ["../secrets.txt", "/etc/passwd", "events/\x00evil.webp"]:
        with pytest.raises(InvalidStoragePathError):
            storage.save(bad_key, b"x")


@pytest.mark.unit
def test_media_service_enforces_size_limit_and_orphan_cleanup(tmp_path: Path) -> None:
    settings = build_test_settings(media_root=tmp_path, media_max_upload_bytes=50_000)
    clock = FakeClock()
    uow = FakeUnitOfWork()
    media_repo = FakeMediaRepository()
    storage = LocalMediaStorage(tmp_path)
    processor = PillowImageProcessor(settings=settings)

    service = MediaService(
        unit_of_work_factory=lambda: uow,
        media_repository=media_repo,
        storage=storage,
        image_processor=processor,
        clock=clock,
        settings=settings,
    )

    with pytest.raises(FileTooLargeError):
        service.upload_event_image(admin_id=uuid4(), raw_bytes=b"x" * 50_001)

    asset = service.upload_event_image(
        admin_id=uuid4(),
        raw_bytes=_make_image_bytes(fmt="PNG", size=(800, 450)),
    )
    assert storage.exists(asset.cover_storage_key)

    # Create an old orphan directly on disk and verify dry-run vs apply
    orphan_asset = MediaAsset(
        id=uuid4(),
        cover_storage_key="events/old-orphan/cover.webp",
        thumbnail_storage_key="events/old-orphan/thumbnail.webp",
        content_type="image/webp",
        size_bytes=100,
        width=100,
        height=100,
        uploaded_by=uuid4(),
        created_at=clock.now() - timedelta(hours=30),
    )
    media_repo.add(orphan_asset)
    storage.save(orphan_asset.cover_storage_key, b"old-cover")
    storage.save(orphan_asset.thumbnail_storage_key, b"old-thumb")

    dry_summary = cleanup_orphan_media(
        media_assets=[asset, orphan_asset],
        referenced_ids={asset.id},
        storage=storage,
        current_time=clock.now(),
        grace_hours=24,
        apply=False,
    )
    assert dry_summary.deleted_count == 0
    assert storage.exists(orphan_asset.cover_storage_key) is True

    apply_summary = cleanup_orphan_media(
        media_assets=[asset, orphan_asset],
        referenced_ids={asset.id},
        storage=storage,
        current_time=clock.now(),
        grace_hours=24,
        apply=True,
    )
    assert apply_summary.deleted_count == 2
    assert storage.exists(orphan_asset.cover_storage_key) is False
    assert storage.exists(asset.cover_storage_key) is True


@pytest.mark.unit
def test_pillow_exif_transpose_and_upload_db_failure_compensation(tmp_path: Path) -> None:
    settings = build_test_settings(media_root=tmp_path)
    processor = PillowImageProcessor(settings=settings)

    # EXIF orientation=6 (90 deg CW): 200x100 raw landscape rotates to 100x200 portrait
    buf = BytesIO()
    img = Image.new("RGB", (200, 100), color=(37, 99, 235))
    exif = img.getexif()
    exif[0x0112] = 6
    img.save(buf, format="JPEG", exif=exif)

    processed = processor.process(buf.getvalue())
    assert processed.cover_width == 100
    assert processed.cover_height == 200

    # If repository fails after storage.save, compensating cleanup must remove both saved files
    class FailingMediaRepo(FakeMediaRepository):
        def add(self, media: MediaAsset) -> None:
            raise RuntimeError("Simulated DB failure")

    storage = LocalMediaStorage(tmp_path)
    failing_service = MediaService(
        unit_of_work_factory=FakeUnitOfWork,
        media_repository=FailingMediaRepo(),
        storage=storage,
        image_processor=processor,
        clock=FakeClock(),
        settings=settings,
    )
    with pytest.raises(RuntimeError, match="Simulated DB failure"):
        failing_service.upload_event_image(
            admin_id=uuid4(),
            raw_bytes=_make_image_bytes(fmt="WEBP", size=(300, 200)),
        )

    assert list(tmp_path.rglob("*.webp")) == []


@pytest.mark.unit
def test_media_service_get_media_bytes_acl_and_variant_boundaries(tmp_path: Path) -> None:
    settings = build_test_settings(media_root=tmp_path)
    media_repo = FakeMediaRepository()
    storage = LocalMediaStorage(tmp_path)
    service = MediaService(
        unit_of_work_factory=FakeUnitOfWork,
        media_repository=media_repo,
        storage=storage,
        image_processor=PillowImageProcessor(settings=settings),
        clock=FakeClock(),
        settings=settings,
    )

    asset = service.upload_event_image(
        admin_id=uuid4(),
        raw_bytes=_make_image_bytes(fmt="PNG", size=(400, 300)),
    )

    with pytest.raises(MediaNotFoundError):
        service.get_media_bytes(media_id=asset.id, variant="original", is_admin=True)
    with pytest.raises(MediaNotFoundError):
        service.get_media_bytes(media_id=uuid4(), variant="cover", is_admin=True)
    with pytest.raises(MediaNotFoundError):
        service.get_media_bytes(media_id=asset.id, variant="cover", is_admin=False)

    content, content_type, is_public = service.get_media_bytes(
        media_id=asset.id, variant="thumbnail", is_admin=True
    )
    assert content_type == "image/webp"
    assert is_public is False
    assert len(content) > 0

    storage.delete(asset.cover_storage_key)
    with pytest.raises(MediaNotFoundError):
        service.get_media_bytes(media_id=asset.id, variant="cover", is_admin=True)
