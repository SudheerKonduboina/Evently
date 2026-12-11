"""Argon2id password hashing abstraction backed by pwdlib."""

from typing import Protocol

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher


class PasswordHasher(Protocol):
    """Protocol for secure password hashing and verification."""

    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...

    def verify_dummy(self, password: str) -> None: ...


class Argon2PasswordHasher:
    """Memory-hard Argon2id password hasher without silent truncation."""

    def __init__(self) -> None:
        self._hasher = PasswordHash((Argon2Hasher(),))
        self._dummy_hash = self._hasher.hash("dummy-timing-equalization-password")

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return self._hasher.verify(password, password_hash)
        except Exception:
            return False

    def verify_dummy(self, password: str) -> None:
        """Execute a dummy hash verification to reduce timing differences."""
        self.verify(password, self._dummy_hash)
