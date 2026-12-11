"""User repository interface."""

from typing import Protocol
from uuid import UUID

from app.modules.users.models import User


class UserRepositoryProtocol(Protocol):
    """Persistence contract for user accounts."""

    def add(self, user: User) -> None: ...

    def get_by_id(self, user_id: UUID) -> User | None: ...

    def get_by_email(self, normalized_email: str) -> User | None: ...
