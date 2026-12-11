"""Refresh session repository protocol."""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.modules.auth.models import RefreshSession


class RefreshSessionRepositoryProtocol(Protocol):
    """Persistence contract for hashed refresh sessions."""

    def add(self, session: RefreshSession) -> None: ...

    def get_by_token_hash(self, token_hash: str) -> RefreshSession | None: ...

    def get_by_token_hash_for_update(self, token_hash: str) -> RefreshSession | None: ...

    def get_family_created_at(self, family_id: UUID) -> datetime | None: ...

    def revoke_family(self, family_id: UUID, revoked_at: datetime) -> None: ...
