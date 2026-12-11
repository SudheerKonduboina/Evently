"""JWT access token provider and cryptographic refresh-token helpers."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from uuid import UUID, uuid4

import jwt
from jwt import InvalidTokenError as PyJwtInvalidTokenError

from app.core.config import Settings
from app.core.request_context import Clock
from app.exceptions.domain import InvalidTokenError, TokenExpiredError


@dataclass(frozen=True)
class AccessTokenClaims:
    """Validated claims extracted from an access JWT."""

    user_id: UUID
    role: str
    jti: str


class TokenProvider(Protocol):
    """Protocol for access JWT issuance/verification and refresh-token generation."""

    def create_access_token(self, *, user_id: UUID, role: str) -> str: ...

    def decode_access_token(self, token: str) -> AccessTokenClaims: ...

    def generate_refresh_token(self) -> str: ...

    def hash_refresh_token(self, raw_token: str) -> str: ...


class JwtTokenProvider:
    """HS256 PyJWT provider using a fixed algorithm allowlist and injectable clock."""

    def __init__(self, *, settings: Settings, clock: Clock) -> None:
        self._secret = settings.jwt_secret_key.get_secret_value()
        self._algorithm = settings.jwt_algorithm
        self._issuer = settings.jwt_issuer
        self._audience = settings.jwt_audience
        self._expire_minutes = settings.access_token_expire_minutes
        self._clock = clock

    def create_access_token(self, *, user_id: UUID, role: str) -> str:
        now = self._clock.now()
        exp = now + timedelta(minutes=self._expire_minutes)
        payload = {
            "sub": str(user_id),
            "role": role,
            "iss": self._issuer,
            "aud": self._audience,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
            "jti": str(uuid4()),
            "token_type": "access",
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def decode_access_token(self, token: str) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                issuer=self._issuer,
                audience=self._audience,
                options={
                    "require": ["sub", "iss", "aud", "iat", "exp", "jti", "token_type"],
                    "verify_exp": False,
                },
            )
        except PyJwtInvalidTokenError as exc:
            raise InvalidTokenError() from exc

        if payload.get("token_type") != "access":
            raise InvalidTokenError()

        exp_raw = payload.get("exp")
        if not isinstance(exp_raw, (int, float)):
            raise InvalidTokenError()
        if int(self._clock.now().timestamp()) >= int(exp_raw):
            raise TokenExpiredError()

        try:
            user_id = UUID(str(payload["sub"]))
        except (ValueError, TypeError) as exc:
            raise InvalidTokenError() from exc

        role = str(payload.get("role", ""))
        jti = str(payload.get("jti", ""))
        if not role or not jti:
            raise InvalidTokenError()

        return AccessTokenClaims(user_id=user_id, role=role, jti=jti)

    def generate_refresh_token(self) -> str:
        return secrets.token_urlsafe(48)

    def hash_refresh_token(self, raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
