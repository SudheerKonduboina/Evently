"""Role-based authorization dependencies."""

import logging
from typing import Annotated

from fastapi import Depends

from app.api.dependencies.authentication import get_current_user
from app.core.constants import UserRole
from app.exceptions.domain import PermissionDeniedError
from app.modules.users.models import User

logger = logging.getLogger("app.auth")


def require_admin(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Enforce administrator RBAC on restricted management routes."""
    if current_user.role != UserRole.ADMIN.value:
        logger.warning(
            "Administrator access denied",
            extra={
                "event": "ADMIN_ACCESS_DENIED",
                "user_id": str(current_user.id),
            },
        )
        raise PermissionDeniedError()
    return current_user
