"""SQLAlchemy repository for refresh-token sessions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.auth.models import RefreshSession


class SqlAlchemyRefreshSessionRepository:
    """Refresh-session persistence using PostgreSQL row locking on rotation."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, refresh_session: RefreshSession) -> None:
        self._session.add(refresh_session)

    def get_by_token_hash(self, token_hash: str) -> RefreshSession | None:
        statement = select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        return self._session.execute(statement).scalar_one_or_none()

    def get_by_token_hash_for_update(self, token_hash: str) -> RefreshSession | None:
        statement = (
            select(RefreshSession).where(RefreshSession.token_hash == token_hash).with_for_update()
        )
        return self._session.execute(statement).scalar_one_or_none()

    def get_family_created_at(self, family_id: UUID) -> datetime | None:
        statement = select(func.min(RefreshSession.created_at)).where(
            RefreshSession.family_id == family_id
        )
        return self._session.execute(statement).scalar_one_or_none()

    def revoke_family(self, family_id: UUID, revoked_at: datetime) -> None:
        statement = (
            update(RefreshSession)
            .where(
                RefreshSession.family_id == family_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        self._session.execute(statement)
