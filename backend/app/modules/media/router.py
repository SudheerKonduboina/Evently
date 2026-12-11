"""Presentation-layer HTTP routes for admin image uploads and safe media delivery."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencies.authentication import get_auth_service, get_token_provider
from app.api.dependencies.authorization import require_admin
from app.api.dependencies.services import get_media_service
from app.core.constants import UPLOAD_CHUNK_SIZE_BYTES, UserRole
from app.core.security.token_provider import JwtTokenProvider
from app.exceptions.domain import ApplicationError, FileTooLargeError
from app.modules.auth.service import AuthService
from app.modules.media.schemas import MediaUploadResponse
from app.modules.media.service import MediaService
from app.modules.users.models import User
from app.schemas.errors import ErrorResponse
from app.schemas.response import SuccessResponse

uploads_router = APIRouter(prefix="/uploads", tags=["Uploads"])
media_router = APIRouter(prefix="/media", tags=["Uploads"])

_optional_bearer = HTTPBearer(auto_error=False)


async def _read_bounded_upload(upload: UploadFile, max_bytes: int) -> bytes:
    buffer = bytearray()
    try:
        while chunk := await upload.read(UPLOAD_CHUNK_SIZE_BYTES):
            if len(buffer) + len(chunk) > max_bytes:
                raise FileTooLargeError("The uploaded image exceeds the maximum size limit.")
            buffer.extend(chunk)
        return bytes(buffer)
    finally:
        await upload.close()


def _is_admin_request(
    credentials: HTTPAuthorizationCredentials | None,
    token_provider: JwtTokenProvider,
    auth_service: AuthService,
) -> bool:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return False
    try:
        claims = token_provider.decode_access_token(credentials.credentials)
    except ApplicationError:
        return False
    user = auth_service.get_user_by_id(claims.user_id)
    return user is not None and user.is_active and user.role == UserRole.ADMIN.value


@uploads_router.post(
    "/event-images",
    status_code=201,
    response_model=SuccessResponse[MediaUploadResponse],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def upload_event_image(
    request: Request,
    admin_user: Annotated[User, Depends(require_admin)],
    media_service: Annotated[MediaService, Depends(get_media_service)],
    file: Annotated[UploadFile, File(...)],
) -> SuccessResponse[MediaUploadResponse]:
    """Upload, validate, optimize, and store an event cover image (Administrator only)."""
    max_bytes = request.app.state.settings.media_max_upload_bytes
    raw_bytes = await _read_bounded_upload(file, max_bytes)
    asset = media_service.upload_event_image(admin_id=admin_user.id, raw_bytes=raw_bytes)
    return SuccessResponse(
        message="Event image uploaded successfully.",
        data=MediaUploadResponse(
            media_id=asset.id,
            image_url=f"/api/media/events/{asset.id}/cover",
            thumbnail_url=f"/api/media/events/{asset.id}/thumbnail",
            width=asset.width,
            height=asset.height,
            content_type=asset.content_type,
            size_bytes=asset.size_bytes,
        ),
    )


@media_router.get(
    "/events/{media_id}/{variant}",
    status_code=200,
    responses={404: {"model": ErrorResponse}},
)
def get_event_media(
    media_id: UUID,
    variant: str,
    request: Request,
    media_service: Annotated[MediaService, Depends(get_media_service)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)],
    token_provider: Annotated[JwtTokenProvider, Depends(get_token_provider)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    """Serve optimized WebP cover or thumbnail images with strict variant & access rules."""
    is_admin = _is_admin_request(credentials, token_provider, auth_service)
    content, content_type, is_public = media_service.get_media_bytes(
        media_id=media_id,
        variant=variant,
        is_admin=is_admin,
    )
    cache_seconds = request.app.state.settings.media_public_cache_seconds
    cache_header = f"public, max-age={cache_seconds}" if is_public else "private, no-store"
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": cache_header,
        },
    )
