"""Presentation-layer HTTP router for authentication and session lifecycle."""

from typing import Annotated
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response

from app.api.dependencies.authentication import get_auth_service, get_current_user
from app.core.constants import DEFAULT_REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH
from app.exceptions.domain import PermissionDeniedError, RateLimitExceededError
from app.modules.auth.schemas import (
    AuthTokenPayload,
    LoginRequest,
    LogoutPayload,
    RegisterRequest,
)
from app.modules.auth.service import AuthService, normalize_email
from app.modules.users.models import User
from app.modules.users.schemas import UserPublicResponse
from app.schemas.errors import ErrorResponse
from app.schemas.response import SuccessResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _enforce_rate_limit(
    request: Request,
    *,
    key: str,
    limit: int,
    window_seconds: int,
) -> None:
    settings = request.app.state.settings
    if not settings.rate_limit_enabled:
        return
    limiter = request.app.state.rate_limiter
    allowed, retry_after = limiter.check(key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        raise RateLimitExceededError() if retry_after <= 0 else _RateLimitHttpWrapper(retry_after)


def _RateLimitHttpWrapper(retry_after: int) -> Exception:
    from fastapi import HTTPException

    return HTTPException(
        status_code=429,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def _validate_csrf_origin(request: Request) -> None:
    settings = request.app.state.settings
    origin = request.headers.get("origin")
    if origin:
        if origin.rstrip("/") not in settings.cors_allowed_origins:
            raise PermissionDeniedError("Cross-origin cookie request rejected.")
        return
    referer = request.headers.get("referer")
    if referer:
        parsed = urlparse(referer)
        referer_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
        if referer_origin not in settings.cors_allowed_origins:
            raise PermissionDeniedError("Cross-origin cookie request rejected.")


def _set_refresh_cookie(response: Response, request: Request, token: str) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        key=DEFAULT_REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=REFRESH_COOKIE_PATH,
        max_age=settings.refresh_token_expire_days * 86400,
    )


def _clear_refresh_cookie(response: Response, request: Request) -> None:
    settings = request.app.state.settings
    response.delete_cookie(
        key=DEFAULT_REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=REFRESH_COOKIE_PATH,
    )


@router.post(
    "/register",
    status_code=201,
    response_model=SuccessResponse[UserPublicResponse],
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def register(
    payload: RegisterRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> SuccessResponse[UserPublicResponse]:
    """Register a standard customer account."""
    _enforce_rate_limit(
        request,
        key=f"register:ip:{_client_ip(request)}",
        limit=5,
        window_seconds=600,
    )
    user = auth_service.register(
        name=payload.name,
        email=str(payload.email),
        password=payload.password,
    )

    notifier = getattr(request.app.state, "notification_service", None)
    if notifier is not None:
        background_tasks.add_task(
            notifier.send_welcome_email,
            customer_name=user.name,
            recipient_email=user.email,
        )

    return SuccessResponse(
        message="Account created successfully.",
        data=UserPublicResponse.model_validate(user),
    )


@router.post(
    "/login",
    status_code=200,
    response_model=SuccessResponse[AuthTokenPayload],
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> SuccessResponse[AuthTokenPayload]:
    """Authenticate credentials and issue access JWT + HttpOnly refresh cookie."""
    ip = _client_ip(request)
    normalized_email = normalize_email(str(payload.email))
    _enforce_rate_limit(request, key=f"login:ip:{ip}", limit=5, window_seconds=60)
    _enforce_rate_limit(
        request,
        key=f"login:acct:{normalized_email}",
        limit=5,
        window_seconds=60,
    )

    session_result = auth_service.login(
        email=normalized_email,
        password=payload.password,
    )
    _set_refresh_cookie(response, request, session_result.refresh_token)
    return SuccessResponse(
        message="Login successful.",
        data=AuthTokenPayload(
            access_token=session_result.access_token,
            expires_in=session_result.expires_in,
            user=UserPublicResponse.model_validate(session_result.user),
        ),
    )


@router.get(
    "/me",
    status_code=200,
    response_model=SuccessResponse[UserPublicResponse],
    responses={401: {"model": ErrorResponse}},
)
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> SuccessResponse[UserPublicResponse]:
    """Return the currently authenticated user profile."""
    return SuccessResponse(data=UserPublicResponse.model_validate(current_user))


@router.post(
    "/refresh",
    status_code=200,
    response_model=SuccessResponse[AuthTokenPayload],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
)
def refresh_session(
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> SuccessResponse[AuthTokenPayload]:
    """Rotate refresh cookie and issue a fresh short-lived access JWT."""
    _validate_csrf_origin(request)
    _enforce_rate_limit(
        request,
        key=f"refresh:ip:{_client_ip(request)}",
        limit=20,
        window_seconds=60,
    )

    raw_cookie = request.cookies.get(DEFAULT_REFRESH_COOKIE_NAME)
    session_result = auth_service.refresh(raw_cookie)
    _set_refresh_cookie(response, request, session_result.refresh_token)
    return SuccessResponse(
        data=AuthTokenPayload(
            access_token=session_result.access_token,
            expires_in=session_result.expires_in,
            user=UserPublicResponse.model_validate(session_result.user),
        ),
    )


@router.post(
    "/logout",
    status_code=200,
    response_model=SuccessResponse[LogoutPayload],
    responses={403: {"model": ErrorResponse}},
)
def logout(
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> SuccessResponse[LogoutPayload]:
    """Revoke the active refresh session and clear the refresh cookie."""
    _validate_csrf_origin(request)
    raw_cookie = request.cookies.get(DEFAULT_REFRESH_COOKIE_NAME)
    auth_service.logout(raw_cookie)
    _clear_refresh_cookie(response, request)
    return SuccessResponse(message="Logged out successfully.", data=LogoutPayload())
