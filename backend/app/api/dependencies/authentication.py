"""FastAPI authentication and service dependencies."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.database.session import get_db_session
from app.database.unit_of_work import SqlAlchemyUnitOfWork
from app.exceptions.domain import AuthenticationRequiredError, InvalidTokenError
from app.modules.auth.repository import SqlAlchemyRefreshSessionRepository
from app.modules.auth.service import AuthService
from app.modules.users.models import User
from app.modules.users.protocols import UserRepositoryProtocol
from app.modules.users.repository import SqlAlchemyUserRepository

_bearer_scheme = HTTPBearer(auto_error=False)
_password_hasher = Argon2PasswordHasher()


def get_password_hasher() -> Argon2PasswordHasher:
    return _password_hasher


def get_token_provider(request: Request) -> JwtTokenProvider:
    return JwtTokenProvider(
        settings=request.app.state.settings,
        clock=request.app.state.clock,
    )


def get_user_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> UserRepositoryProtocol:
    return SqlAlchemyUserRepository(session)


def get_auth_service(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> AuthService:
    settings = request.app.state.settings
    clock = request.app.state.clock
    return AuthService(
        unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
        user_repository=SqlAlchemyUserRepository(session),
        session_repository=SqlAlchemyRefreshSessionRepository(session),
        password_hasher=get_password_hasher(),
        token_provider=JwtTokenProvider(settings=settings, clock=clock),
        clock=clock,
        settings=settings,
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    token_provider: Annotated[JwtTokenProvider, Depends(get_token_provider)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    """Authenticate Bearer JWT and verify an active user record exists."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationRequiredError()

    claims = token_provider.decode_access_token(credentials.credentials)
    user = auth_service.get_user_by_id(claims.user_id)
    if user is None or not user.is_active:
        raise InvalidTokenError()
    return user
