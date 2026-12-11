"""Create media_assets and events tables.

Revision ID: 0002_media_events
Revises: 0001_users_sessions
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_media_events"
down_revision: str | Sequence[str] | None = "0001_users_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_assets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cover_storage_key", sa.String(length=255), nullable=False),
        sa.Column("thumbnail_storage_key", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("size_bytes > 0", name="ck_media_size_positive"),
        sa.CheckConstraint("width > 0", name="ck_media_width_positive"),
        sa.CheckConstraint("height > 0", name="ck_media_height_positive"),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name="fk_media_assets_uploaded_by",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cover_storage_key", name="uq_media_cover_key"),
        sa.UniqueConstraint("thumbnail_storage_key", name="uq_media_thumb_key"),
    )
    op.create_table(
        "events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("venue", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("event_datetime", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ticket_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_capacity", sa.Integer(), nullable=False),
        sa.Column("seats_available", sa.Integer(), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("ticket_price >= 0", name="ck_events_ticket_price_non_negative"),
        sa.CheckConstraint("total_capacity >= 0", name="ck_events_capacity_non_negative"),
        sa.CheckConstraint("seats_available >= 0", name="ck_events_available_seats_non_negative"),
        sa.CheckConstraint(
            "seats_available <= total_capacity",
            name="ck_events_available_seats_within_capacity",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_events_created_by",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_assets.id"],
            name="fk_events_media_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_code", name="uq_events_event_code"),
    )
    op.create_index(
        "ix_events_active_datetime",
        "events",
        ["event_datetime", "id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_events_category", "events", ["category"])
    op.create_index("ix_events_ticket_price", "events", ["ticket_price"])
    op.create_index("ix_events_media_id", "events", ["media_id"])


def downgrade() -> None:
    op.drop_index("ix_events_media_id", table_name="events")
    op.drop_index("ix_events_ticket_price", table_name="events")
    op.drop_index("ix_events_category", table_name="events")
    op.drop_index("ix_events_active_datetime", table_name="events")
    op.drop_table("events")
    op.drop_table("media_assets")
