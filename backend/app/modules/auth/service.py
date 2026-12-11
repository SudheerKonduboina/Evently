"""Application service owning user registration, login, and refresh-token rotation."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

from app.core.config import Settings
from app.core.constants import UserRole
from app.core.request_context import Clock
from app.core.security.password_hasher import PasswordHasher
from app.core.security.token_provider import TokenProvider
from app.database.unit_of_work import UnitOfWork
from app.exceptions.domain import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidTokenError,
    TokenExpiredError,
)
from app.modules.auth.models import RefreshSession
from app.modules.auth.protocols import RefreshSessionRepositoryProtocol
from app.modules.users.models import User
from app.modules.users.protocols import UserRepositoryProtocol
from app.utils.sensitive_data import mask_email

logger = logging.getLogger("app.auth")


def normalize_email(email: str) -> str:
    """Normalize email addresses consistently prior to lookup or persistence."""
    return email.strip().lower()


@dataclass(frozen=True)
class AuthSessionResult:
    """Internal service result containing access JWT, raw refresh token, and user."""

    access_token: str
    refresh_token: str
    expires_in: int
    user: User


class AuthService:
    """Coordinates authentication workflows, password hashing, and token rotation."""

    def __init__(
        self,
        *,
        unit_of_work_factory: Callable[[], UnitOfWork],
        user_repository: UserRepositoryProtocol,
        session_repository: RefreshSessionRepositoryProtocol,
        password_hasher: PasswordHasher,
        token_provider: TokenProvider,
        clock: Clock,
        settings: Settings,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._user_repo = user_repository
        self._session_repo = session_repository
        self._hasher = password_hasher
        self._tokens = token_provider
        self._clock = clock
        self._settings = settings

    def get_user_by_id(self, user_id: object) -> User | None:
        return self._user_repo.get_by_id(user_id)  # type: ignore[arg-type]

    def register(self, *, name: str, email: str, password: str) -> User:
        normalized = normalize_email(email)
        now = self._clock.now()

        with self._uow_factory():
            if self._user_repo.get_by_email(normalized) is not None:
                raise EmailAlreadyExistsError()

            user = User(
                id=uuid4(),
                name=name.strip(),
                email=normalized,
                password_hash=self._hasher.hash(password),
                role=UserRole.USER.value,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            self._user_repo.add(user)

        logger.info(
            "User registered",
            extra={
                "event": "USER_REGISTERED",
                "user_id": str(user.id),
                "outcome": mask_email(normalized),
            },
        )
        return user

    def login(self, *, email: str, password: str) -> AuthSessionResult:
        normalized = normalize_email(email)
        now = self._clock.now()
        user = self._user_repo.get_by_email(normalized)

        if user is None:
            self._hasher.verify_dummy(password)
            logger.warning(
                "Login failed",
                extra={"event": "LOGIN_FAILED", "reason": "invalid_credentials"},
            )
            raise InvalidCredentialsError()

        if not self._hasher.verify(password, user.password_hash):
            logger.warning(
                "Login failed",
                extra={
                    "event": "LOGIN_FAILED",
                    "user_id": str(user.id),
                    "reason": "invalid_credentials",
                },
            )
            raise InvalidCredentialsError()

        if not user.is_active:
            logger.warning(
                "Login failed for inactive account",
                extra={
                    "event": "LOGIN_FAILED",
                    "user_id": str(user.id),
                    "reason": "inactive_account",
                },
            )
            raise InvalidCredentialsError()

        raw_refresh = self._tokens.generate_refresh_token()
        token_hash = self._tokens.hash_refresh_token(raw_refresh)
        session = RefreshSession(
            id=uuid4(),
            user_id=user.id,
            token_hash=token_hash,
            family_id=uuid4(),
            expires_at=now + timedelta(days=self._settings.refresh_token_expire_days),
            revoked_at=None,
            replaced_by_id=None,
            created_at=now,
        )

        with self._uow_factory():
            self._session_repo.add(session)

        access_token = self._tokens.create_access_token(user_id=user.id, role=user.role)
        logger.info(
            "Login succeeded",
            extra={"event": "LOGIN_SUCCEEDED", "user_id": str(user.id)},
        )
        return AuthSessionResult(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=user,
        )

    def refresh(self, raw_refresh_token: str | None) -> AuthSessionResult:
        if not raw_refresh_token:
            raise InvalidTokenError()

        now = self._clock.now()
        token_hash = self._tokens.hash_refresh_token(raw_refresh_token)
        reuse_detected_for_user: str | None = None
        new_raw_refresh = self._tokens.generate_refresh_token()
        new_hash = self._tokens.hash_refresh_token(new_raw_refresh)
        user: User | None = None

        with self._uow_factory() as uow:
            existing = self._session_repo.get_by_token_hash_for_update(token_hash)
            if existing is None:
                raise InvalidTokenError()

            if existing.revoked_at is not None:
                self._session_repo.revoke_family(existing.family_id, now)
                reuse_detected_for_user = str(existing.user_id)
            else:
                if existing.expires_at <= now:
                    raise TokenExpiredError()

                family_started = self._session_repo.get_family_created_at(existing.family_id)
                if family_started is not None:
                    max_age_deadline = family_started + timedelta(
                        days=self._settings.session_max_age_days
                    )
                    if now >= max_age_deadline:
                        raise TokenExpiredError()

                user = self._user_repo.get_by_id(existing.user_id)
                if user is None or not user.is_active:
                    raise InvalidTokenError()

                replacement_id = uuid4()
                replacement = RefreshSession(
                    id=replacement_id,
                    user_id=user.id,
                    token_hash=new_hash,
                    family_id=existing.family_id,
                    expires_at=now + timedelta(days=self._settings.refresh_token_expire_days),
                    revoked_at=None,
                    replaced_by_id=None,
                    created_at=now,
                )
                self._session_repo.add(replacement)
                # Flush child replacement before referencing it on self-referential FK.
                uow.flush()
                existing.revoked_at = now
                existing.replaced_by_id = replacement_id

        if reuse_detected_for_user is not None:
            logger.warning(
                "Refresh token reuse detected",
                extra={
                    "event": "AUTH_TOKEN_REUSE_DETECTED",
                    "user_id": reuse_detected_for_user,
                },
            )
            raise InvalidTokenError()

        if user is None:
            raise InvalidTokenError()
        access_token = self._tokens.create_access_token(user_id=user.id, role=user.role)
        logger.info(
            "Session token refreshed",
            extra={"event": "TOKEN_REFRESHED", "user_id": str(user.id)},
        )
        return AuthSessionResult(
            access_token=access_token,
            refresh_token=new_raw_refresh,
            expires_in=self._settings.access_token_expire_minutes * 60,
            user=user,
        )

    def logout(self, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token:
            return
        now = self._clock.now()
        token_hash = self._tokens.hash_refresh_token(raw_refresh_token)
        user_id_str: str | None = None

        with self._uow_factory():
            existing = self._session_repo.get_by_token_hash_for_update(token_hash)
            if existing is not None and existing.revoked_at is None:
                existing.revoked_at = now
                user_id_str = str(existing.user_id)

        if user_id_str is not None:
            logger.info(
                "User logged out",
                extra={"event": "LOGOUT_COMPLETED", "user_id": user_id_str},
            )
