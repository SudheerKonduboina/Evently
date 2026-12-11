"""SQLAlchemy repository for media assets."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.media.models import MediaAsset


class SqlAlchemyMediaRepository:
    """PostgreSQL persistence for MediaAsset records."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, asset: MediaAsset) -> None:
        self._session.add(asset)

    def get_by_id(self, media_id: UUID) -> MediaAsset | None:
        statement = select(MediaAsset).where(MediaAsset.id == media_id)
        return self._session.execute(statement).scalar_one_or_none()

    def is_referenced_by_active_event(self, media_id: UUID) -> bool:
        statement = select(func.count(Event.id)).where(
            Event.media_id == media_id,
            Event.deleted_at.is_(None),
        )
        return int(self._session.execute(statement).scalar_one()) > 0
