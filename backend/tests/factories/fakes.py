"""Deterministic in-memory fakes and test factories for isolated unit and API tests."""

from datetime import UTC, datetime, timedelta
from types import TracebackType
from uuid import UUID

from app.core.config import Settings
from app.core.constants import BookingStatus, UserRole
from app.modules.auth.models import RefreshSession
from app.modules.users.models import User


def build_test_settings(**overrides: object) -> Settings:
    """Create isolated test Settings without touching local .env."""
    base: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+psycopg://event_test:strong-test-pass@localhost:5432/event_booking_test",
        "jwt_secret_key": "test-jwt-secret-key-at-least-48-characters-long-001",
        "ticket_signing_secret": "test-ticket-secret-key-at-least-48-characters-001",
        "frontend_origin": "http://localhost:5173",
        "frontend_base_url": "http://localhost:5173",
        "cors_allowed_origins": ["http://localhost:5173"],
        "email_enabled": False,
        "email_backend": "fake",
    }
    base.update(overrides)
    return Settings(**base)


class FakeClock:
    """Controllable UTC clock for deterministic expiration and window tests."""

    def __init__(self, initial: datetime | None = None) -> None:
        self._now = initial or datetime(2026, 12, 11, 10, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> datetime:
        self._now = self._now + timedelta(**kwargs)
        return self._now


class FakeUnitOfWork:
    """In-memory Unit of Work tracking commit and rollback calls."""

    def __init__(self) -> None:
        self.committed = 0
        self.rolled_back = 0

    def __enter__(self) -> "FakeUnitOfWork":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1

    def flush(self) -> None:
        pass


class FakeUserRepository:
    """In-memory implementation of UserRepositoryProtocol."""

    def __init__(self) -> None:
        self.users_by_id: dict[UUID, User] = {}

    def add(self, user: User) -> None:
        self.users_by_id[user.id] = user

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.users_by_id.get(user_id)

    def get_by_email(self, normalized_email: str) -> User | None:
        for user in self.users_by_id.values():
            if user.email == normalized_email:
                return user
        return None


class FakeRefreshSessionRepository:
    """In-memory implementation of RefreshSessionRepositoryProtocol."""

    def __init__(self) -> None:
        self.sessions_by_id: dict[UUID, RefreshSession] = {}

    def add(self, session: RefreshSession) -> None:
        self.sessions_by_id[session.id] = session

    def get_by_token_hash(self, token_hash: str) -> RefreshSession | None:
        for session in self.sessions_by_id.values():
            if session.token_hash == token_hash:
                return session
        return None

    def get_by_token_hash_for_update(self, token_hash: str) -> RefreshSession | None:
        return self.get_by_token_hash(token_hash)

    def get_family_created_at(self, family_id: UUID) -> datetime | None:
        times = [s.created_at for s in self.sessions_by_id.values() if s.family_id == family_id]
        return min(times) if times else None

    def revoke_family(self, family_id: UUID, revoked_at: datetime) -> None:
        for session in self.sessions_by_id.values():
            if session.family_id == family_id and session.revoked_at is None:
                session.revoked_at = revoked_at


__all__ = [
    "BookingStatus",
    "FakeClock",
    "FakeRefreshSessionRepository",
    "FakeUnitOfWork",
    "FakeUserRepository",
    "UserRole",
    "build_test_settings",
]
