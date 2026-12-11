"""Controlled database-backed administrator provisioning CLI."""

import logging
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from getpass import getpass
from uuid import uuid4

from pydantic import EmailStr, TypeAdapter, ValidationError

from app.core.config import Settings
from app.core.constants import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, UserRole
from app.core.security.password_hasher import Argon2PasswordHasher, PasswordHasher
from app.database.engine import build_engine
from app.database.session import build_session_factory
from app.database.unit_of_work import SqlAlchemyUnitOfWork, UnitOfWork
from app.exceptions.domain import EmailAlreadyExistsError, ValidationDomainError
from app.modules.auth.service import normalize_email
from app.modules.users.models import User
from app.modules.users.protocols import UserRepositoryProtocol
from app.modules.users.repository import SqlAlchemyUserRepository

logger = logging.getLogger("app.admin_cli")
_EMAIL_ADAPTER = TypeAdapter(EmailStr)


def create_administrator(
    *,
    name: str,
    email: str,
    password: str,
    unit_of_work_factory: Callable[[], UnitOfWork],
    user_repository: UserRepositoryProtocol,
    password_hasher: PasswordHasher,
) -> User:
    """Validate inputs, reject duplicates without promotion, and persist an admin account."""
    trimmed_name = name.strip()
    if not trimmed_name or len(trimmed_name) > 120:
        raise ValidationDomainError("Administrator name must be between 1 and 120 characters.")

    normalized_email = normalize_email(email)
    try:
        _EMAIL_ADAPTER.validate_python(normalized_email)
    except ValidationError as exc:
        raise ValidationDomainError("Administrator email must be a valid email address.") from exc

    if len(password) < MIN_PASSWORD_LENGTH or len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationDomainError(
            f"Password must be between {MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH} characters."
        )

    now = datetime.now(UTC)
    with unit_of_work_factory():
        if user_repository.get_by_email(normalized_email) is not None:
            raise EmailAlreadyExistsError(
                "An account with this email already exists and cannot be promoted or overwritten."
            )

        admin = User(
            id=uuid4(),
            name=trimmed_name,
            email=normalized_email,
            password_hash=password_hasher.hash(password),
            role=UserRole.ADMIN.value,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        user_repository.add(admin)

    logger.info(
        "Administrator provisioned",
        extra={"event": "ADMIN_ACCOUNT_CREATED", "user_id": str(admin.id)},
    )
    return admin


def main() -> int:
    """Interactive CLI entrypoint prompting securely for administrator details."""
    name = input("Administrator name: ").strip()
    email = input("Administrator email: ").strip()
    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")

    if password != confirmation:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1

    settings = Settings()
    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    try:
        with session_factory() as session:
            create_administrator(
                name=name,
                email=email,
                password=password,
                unit_of_work_factory=lambda: SqlAlchemyUnitOfWork(session),
                user_repository=SqlAlchemyUserRepository(session),
                password_hasher=Argon2PasswordHasher(),
            )
    except (ValidationDomainError, EmailAlreadyExistsError) as exc:
        print(f"Error: {exc.public_message}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    print("Administrator account created successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
