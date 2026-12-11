"""Unit tests for controlled database-backed administrator provisioning CLI (ADM-001..ADM-014).

AI-assisted test specification reviewed against Part 3 Sections 3 and 10.
"""

import pytest

from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.exceptions.domain import EmailAlreadyExistsError, ValidationDomainError
from scripts.create_admin import create_administrator
from tests.factories.fakes import FakeUnitOfWork, FakeUserRepository


@pytest.mark.unit
def test_create_administrator_persists_hashed_admin_account() -> None:
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    hasher = Argon2PasswordHasher()

    admin = create_administrator(
        name="Platform Admin",
        email="Admin@Example.com",
        password="AdminStrongPassword123!",
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        password_hasher=hasher,
    )

    assert admin.role == UserRole.ADMIN.value
    assert admin.email == "admin@example.com"
    assert admin.password_hash.startswith("$argon2id$")
    assert hasher.verify("AdminStrongPassword123!", admin.password_hash)
    assert uow.committed == 1


@pytest.mark.unit
def test_create_administrator_rejects_weak_password_and_does_not_promote_existing_user() -> None:
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    hasher = Argon2PasswordHasher()

    with pytest.raises(ValidationDomainError):
        create_administrator(
            name="Admin",
            email="admin@example.com",
            password="short",
            unit_of_work_factory=lambda: uow,
            user_repository=user_repo,
            password_hasher=hasher,
        )

    existing = create_administrator(
        name="First Admin",
        email="taken@example.com",
        password="AdminStrongPassword123!",
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        password_hasher=hasher,
    )
    existing.role = UserRole.USER.value

    with pytest.raises(EmailAlreadyExistsError):
        create_administrator(
            name="Escalated",
            email="TAKEN@example.com",
            password="AdminStrongPassword123!",
            unit_of_work_factory=lambda: uow,
            user_repository=user_repo,
            password_hasher=hasher,
        )

    assert user_repo.get_by_id(existing.id).role == UserRole.USER.value
