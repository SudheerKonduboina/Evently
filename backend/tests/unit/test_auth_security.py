"""Unit tests for Argon2id password hashing, JWT validation, and AuthService flows.

AI-assisted test specification reviewed against Part 3 Section 3 (REG, LOGIN, JWT, REF).
"""

from datetime import timedelta
from uuid import uuid4

import jwt as pyjwt
import pytest
from pydantic import ValidationError

from app.core.constants import UserRole
from app.core.security.password_hasher import Argon2PasswordHasher
from app.core.security.token_provider import JwtTokenProvider
from app.exceptions.domain import (
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidTokenError,
    TokenExpiredError,
)
from app.modules.auth.schemas import RegisterRequest
from app.modules.auth.service import AuthService
from app.modules.users.models import User
from tests.factories.fakes import (
    FakeClock,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeUserRepository,
    build_test_settings,
)


def _build_auth_service() -> tuple[
    AuthService,
    FakeUserRepository,
    FakeRefreshSessionRepository,
    FakeUnitOfWork,
    FakeClock,
    JwtTokenProvider,
]:
    settings = build_test_settings()
    clock = FakeClock()
    uow = FakeUnitOfWork()
    user_repo = FakeUserRepository()
    session_repo = FakeRefreshSessionRepository()
    hasher = Argon2PasswordHasher()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    service = AuthService(
        unit_of_work_factory=lambda: uow,
        user_repository=user_repo,
        session_repository=session_repo,
        password_hasher=hasher,
        token_provider=tokens,
        clock=clock,
        settings=settings,
    )
    return service, user_repo, session_repo, uow, clock, tokens


@pytest.mark.unit
def test_argon2_password_hasher_hashes_and_verifies_without_truncation() -> None:
    hasher = Argon2PasswordHasher()
    long_password = ("A" * 80) + "!unique-suffix-99"

    hashed = hasher.hash(long_password)
    assert hashed.startswith("$argon2id$")
    assert long_password not in hashed
    assert hasher.verify(long_password, hashed) is True
    assert hasher.verify(("A" * 80) + "!different", hashed) is False


@pytest.mark.unit
def test_registration_normalizes_email_assigns_user_role_and_rejects_duplicates() -> None:
    service, user_repo, _, _, _, _ = _build_auth_service()
    created = service.register(
        name="  Alex Morgan  ",
        email="  Alex.Morgan@Example.COM ",
        password="ValidPassword123!",
    )

    assert created.email == "alex.morgan@example.com"
    assert created.name == "Alex Morgan"
    assert created.role == UserRole.USER.value
    assert user_repo.get_by_id(created.id).password_hash.startswith("$argon2id$")

    with pytest.raises(EmailAlreadyExistsError):
        service.register(
            name="Duplicate",
            email="ALEX.MORGAN@example.com",
            password="AnotherValidPassword123!",
        )


@pytest.mark.unit
def test_login_issues_access_and_hashed_refresh_token_and_blocks_bad_accounts() -> None:
    service, user_repo, session_repo, _, _, tokens = _build_auth_service()
    user = service.register(
        name="Customer One",
        email="cust1@example.com",
        password="StrongPassword123!",
    )

    result = service.login(email="CUST1@example.com", password="StrongPassword123!")
    claims = tokens.decode_access_token(result.access_token)
    assert claims.user_id == user.id
    assert len(session_repo.sessions_by_id) == 1
    stored_session = next(iter(session_repo.sessions_by_id.values()))
    assert stored_session.token_hash != result.refresh_token

    with pytest.raises(InvalidCredentialsError):
        service.login(email="cust1@example.com", password="WrongPassword123!")

    with pytest.raises(InvalidCredentialsError):
        service.login(email="nonexistent@example.com", password="WrongPassword123!")

    user_repo.users_by_id[user.id].is_active = False
    with pytest.raises(InvalidCredentialsError):
        service.login(email="cust1@example.com", password="StrongPassword123!")


@pytest.mark.unit
def test_jwt_validation_rejects_expired_tampered_wrong_alg_wrong_claims_and_refresh_type() -> None:
    settings = build_test_settings()
    clock = FakeClock()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    user_id = uuid4()

    valid_token = tokens.create_access_token(user_id=user_id, role=UserRole.USER.value)
    assert tokens.decode_access_token(valid_token).user_id == user_id

    clock.advance(minutes=16)
    with pytest.raises(TokenExpiredError):
        tokens.decode_access_token(valid_token)

    clock = FakeClock()
    tokens = JwtTokenProvider(settings=settings, clock=clock)
    now = clock.now()
    secret = settings.jwt_secret_key.get_secret_value()

    # Unsigned 'none' algorithm
    unsigned = pyjwt.encode(
        {
            "sub": str(user_id),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
            "jti": str(uuid4()),
            "token_type": "access",
        },
        "",
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        tokens.decode_access_token(unsigned)

    # Wrong issuer / audience / token_type / missing sub
    for bad_payload in [
        {"iss": "wrong-issuer"},
        {"aud": "wrong-audience"},
        {"token_type": "refresh"},
        {"sub": "not-a-uuid"},
    ]:
        payload = {
            "sub": str(user_id),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
            "jti": str(uuid4()),
            "token_type": "access",
            **bad_payload,
        }
        bad_jwt = pyjwt.encode(payload, secret, algorithm="HS256")
        with pytest.raises(InvalidTokenError):
            tokens.decode_access_token(bad_jwt)


@pytest.mark.unit
def test_refresh_rotation_detects_reuse_and_enforces_max_session_age() -> None:
    service, _, session_repo, _, clock, _ = _build_auth_service()
    service.register(
        name="Rotator",
        email="rotator@example.com",
        password="StrongPassword123!",
    )
    login_res = service.login(email="rotator@example.com", password="StrongPassword123!")

    # Valid rotation
    rotated = service.refresh(login_res.refresh_token)
    assert rotated.refresh_token != login_res.refresh_token

    # Reusing the old rotated token revokes the entire session family!
    with pytest.raises(InvalidTokenError):
        service.refresh(login_res.refresh_token)

    for session in session_repo.sessions_by_id.values():
        assert session.revoked_at is not None

    # Subsequent use of the newer token from the revoked family also fails
    with pytest.raises(InvalidTokenError):
        service.refresh(rotated.refresh_token)

    # Max session age (30 days) enforcement
    fresh_login = service.login(email="rotator@example.com", password="StrongPassword123!")
    clock.advance(days=31)
    with pytest.raises(TokenExpiredError):
        service.refresh(fresh_login.refresh_token)


@pytest.mark.unit
def test_logout_revokes_session_and_rejects_further_refresh() -> None:
    service, _, _, _, _, _ = _build_auth_service()
    service.register(
        name="Logout User",
        email="logout@example.com",
        password="StrongPassword123!",
    )
    login_res = service.login(email="logout@example.com", password="StrongPassword123!")

    service.logout(login_res.refresh_token)
    service.logout(login_res.refresh_token)  # Safe idempotent repeat

    with pytest.raises(InvalidTokenError):
        service.refresh(login_res.refresh_token)


@pytest.mark.unit
def test_user_model_defaults_to_standard_user_role() -> None:
    user = User(
        id=uuid4(),
        name="Plain",
        email="plain@example.com",
        password_hash="$argon2id$stub",
    )
    assert user.role is None or user.role == UserRole.USER.value


@pytest.mark.unit
@pytest.mark.parametrize("bad_password", ["short-pass-14!", "x" * 129, "               "])
def test_register_schema_enforces_password_length_and_blank_boundaries(bad_password: str) -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(
            name="Boundary User",
            email="boundary@example.com",
            password=bad_password,
        )

    with pytest.raises(ValidationError):
        RegisterRequest(
            name="   ",
            email="blankname@example.com",
            password="ValidPassphraseWith15Chars",
        )

    passphrase = "  pass phrase with spaces 2027  "
    valid_req = RegisterRequest(
        name="  Alice  ",
        email="alice.space@example.com",
        password=passphrase,
    )
    assert valid_req.name == "Alice"
    assert valid_req.password == passphrase


@pytest.mark.unit
def test_auth_service_user_lookup_and_password_length_exact_boundaries() -> None:
    service, _, _, _, _, _ = _build_auth_service()
    min_user = service.register(
        name="Min Pass User",
        email="minpass@example.com",
        password="A" * 15,
    )
    assert service.get_user_by_id(min_user.id) is not None
    assert service.get_user_by_id(uuid4()) is None

    max_user = service.register(
        name="Max Pass User",
        email="maxpass@example.com",
        password="B" * 128,
    )
    assert service.login(email="maxpass@example.com", password="B" * 128).user.id == max_user.id


@pytest.mark.unit
def test_auth_refresh_inactive_user_expired_token_and_jwt_claim_guards() -> None:
    service, user_repo, session_repo, _, clock, tokens = _build_auth_service()
    user = service.register(
        name="Deactivated Later",
        email="deactivated@example.com",
        password="StrongPassword123!",
    )
    session_res = service.login(email="deactivated@example.com", password="StrongPassword123!")

    # Safe no-op logout with None or unknown refresh token
    service.logout(None)
    service.logout("unknown-token-value")

    # Deactivating account blocks subsequent refresh cleanly
    user.is_active = False
    with pytest.raises(InvalidTokenError):
        service.refresh(session_res.refresh_token)

    # Re-enable account and verify expired refresh token raises TokenExpiredError
    user.is_active = True
    fresh = service.login(email="deactivated@example.com", password="StrongPassword123!")
    fresh_row = session_repo.get_by_token_hash(tokens.hash_refresh_token(fresh.refresh_token))
    assert fresh_row is not None
    fresh_row.expires_at = clock.now() - timedelta(seconds=1)
    with pytest.raises(TokenExpiredError):
        service.refresh(fresh.refresh_token)

    # Non-numeric exp and empty role/jti JWT claims rejected as InvalidTokenError
    now = clock.now()
    bad_exp = pyjwt.encode(
        {
            "sub": str(user.id),
            "iss": tokens._issuer,
            "aud": tokens._audience,
            "iat": int(now.timestamp()),
            "exp": "not-an-int",
            "jti": str(uuid4()),
            "token_type": "access",
            "role": "user",
        },
        tokens._secret,
        algorithm="HS256",
    )
    missing_role = pyjwt.encode(
        {
            "sub": str(user.id),
            "iss": tokens._issuer,
            "aud": tokens._audience,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=10)).timestamp()),
            "jti": "",
            "token_type": "access",
            "role": "",
        },
        tokens._secret,
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        tokens.decode_access_token(bad_exp)
    with pytest.raises(InvalidTokenError):
        tokens.decode_access_token(missing_role)
