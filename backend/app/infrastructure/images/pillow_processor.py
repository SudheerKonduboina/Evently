"""Pillow image content validator, EXIF stripper, and WebP optimizer."""

import warnings
from dataclasses import dataclass
from io import BytesIO
from typing import Protocol

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import Settings
from app.core.constants import ALLOWED_IMAGE_FORMATS
from app.exceptions.domain import UnsupportedImageFormatError, ValidationDomainError


@dataclass(frozen=True)
class ProcessedImageVariants:
    """Optimized WebP cover and thumbnail outputs."""

    cover_bytes: bytes
    thumbnail_bytes: bytes
    cover_width: int
    cover_height: int
    thumbnail_width: int
    thumbnail_height: int
    content_type: str = "image/webp"


class ImageProcessor(Protocol):
    """Protocol for decoding, validating, and optimizing event images."""

    def process(self, source: bytes) -> ProcessedImageVariants: ...


def _resize_to_max_width(image: Image.Image, max_width: int) -> Image.Image:
    copy = image.copy()
    if copy.width > max_width:
        ratio = max_width / copy.width
        new_height = max(1, round(copy.height * ratio))
        copy = copy.resize((max_width, new_height), Image.Resampling.LANCZOS)
    return copy


def _encode_webp(image: Image.Image, quality: int) -> bytes:
    buf = BytesIO()
    image.save(buf, format="WEBP", quality=quality, method=4)
    return buf.getvalue()


class PillowImageProcessor:
    """Validates real image content, prevents decompression bombs, and strips EXIF."""

    def __init__(self, *, settings: Settings) -> None:
        self._max_width = settings.media_max_width
        self._max_height = settings.media_max_height
        self._max_pixels = settings.media_max_pixels
        self._cover_max_width = settings.media_cover_max_width
        self._thumb_max_width = settings.media_thumbnail_max_width
        self._cover_quality = settings.media_cover_quality
        self._thumb_quality = settings.media_thumbnail_quality

    def process(self, source: bytes) -> ProcessedImageVariants:
        if not source:
            raise UnsupportedImageFormatError("Empty image upload is not permitted.")

        previous_max_pixels = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = self._max_pixels
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                try:
                    with Image.open(BytesIO(source)) as verified:
                        if verified.format not in ALLOWED_IMAGE_FORMATS:
                            raise UnsupportedImageFormatError()
                        verified.verify()

                    with Image.open(BytesIO(source)) as decoded:
                        if decoded.format not in ALLOWED_IMAGE_FORMATS:
                            raise UnsupportedImageFormatError()
                        if getattr(decoded, "n_frames", 1) != 1:
                            raise UnsupportedImageFormatError("Animated images are not supported.")

                        width, height = decoded.size
                        if (
                            width <= 0
                            or height <= 0
                            or width > self._max_width
                            or height > self._max_height
                            or (width * height) > self._max_pixels
                        ):
                            raise ValidationDomainError(
                                f"Image dimensions must not exceed "
                                f"{self._max_width}x{self._max_height} pixels."
                            )

                        decoded.load()
                        normalized = ImageOps.exif_transpose(decoded)
                        if normalized.mode not in {"RGB", "RGBA"}:
                            target_mode = "RGBA" if "A" in normalized.getbands() else "RGB"
                            normalized = normalized.convert(target_mode)

                        cover_img = _resize_to_max_width(normalized, self._cover_max_width)
                        thumb_img = _resize_to_max_width(normalized, self._thumb_max_width)

                        cover_bytes = _encode_webp(cover_img, self._cover_quality)
                        thumb_bytes = _encode_webp(thumb_img, self._thumb_quality)

                        return ProcessedImageVariants(
                            cover_bytes=cover_bytes,
                            thumbnail_bytes=thumb_bytes,
                            cover_width=cover_img.width,
                            cover_height=cover_img.height,
                            thumbnail_width=thumb_img.width,
                            thumbnail_height=thumb_img.height,
                        )
                except Image.DecompressionBombError as exc:
                    raise ValidationDomainError("Image exceeds maximum safe pixel count.") from exc
                except Image.DecompressionBombWarning as exc:
                    raise ValidationDomainError("Image exceeds maximum safe pixel count.") from exc
                except UnidentifiedImageError as exc:
                    raise UnsupportedImageFormatError() from exc
                except (OSError, SyntaxError, ValueError) as exc:
                    # Pillow PNG verification raises SyntaxError on invalid CRC chunks.
                    raise ValidationDomainError("Corrupted or truncated image file.") from exc
        finally:
            Image.MAX_IMAGE_PIXELS = previous_max_pixels
