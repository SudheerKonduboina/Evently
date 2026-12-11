"""SQLAlchemy repository for user persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.users.models import User


class SqlAlchemyUserRepository:
    """User repository backed by SQLAlchemy Session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(user)

    def get_by_id(self, user_id: UUID) -> User | None:
        statement = select(User).where(User.id == user_id)
        return self._session.execute(statement).scalar_one_or_none()

    def get_by_email(self, normalized_email: str) -> User | None:
        statement = select(User).where(User.email == normalized_email)
        return self._session.execute(statement).scalar_one_or_none()
