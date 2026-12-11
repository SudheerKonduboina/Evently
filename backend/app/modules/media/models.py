"""SQLAlchemy ORM model for validated event media metadata."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


class MediaAsset(Base):
    """Metadata for optimized WebP event cover and thumbnail images."""

    __tablename__ = "media_assets"
    __table_args__ = (
        UniqueConstraint("cover_storage_key", name="uq_media_cover_key"),
        UniqueConstraint("thumbnail_storage_key", name="uq_media_thumb_key"),
        CheckConstraint("size_bytes > 0", name="ck_media_size_positive"),
        CheckConstraint("width > 0", name="ck_media_width_positive"),
        CheckConstraint("height > 0", name="ck_media_height_positive"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    cover_storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    thumbnail_storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    uploaded_by: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", name="fk_media_assets_uploaded_by", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
