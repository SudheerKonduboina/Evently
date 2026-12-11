"""Local filesystem media storage adapter with traversal protection and atomic writes."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol

_SAFE_KEY_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9/_.-]{1,240}$")


class InvalidStoragePathError(ValueError):
    """Raised when a storage key attempts traversal or escapes the configured root."""


class MediaStorage(Protocol):
    """Protocol for saving, reading, checking, and deleting media byte blobs."""

    def save(self, key: str, content: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def exists(self, key: str) -> bool: ...


class LocalMediaStorage:
    """Stores media files inside a dedicated directory outside source code."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _resolve_path(self, key: str) -> Path:
        if not key or "\x00" in key or key.startswith("/") or key.startswith("\\"):
            raise InvalidStoragePathError("Invalid media storage key.")
        if ".." in key.split("/") or ".." in key.split("\\"):
            raise InvalidStoragePathError("Path traversal is not permitted.")
        if not _SAFE_KEY_RE.match(key):
            raise InvalidStoragePathError("Unsupported storage key format.")

        target = (self._root / key).resolve()
        if not target.is_relative_to(self._root):
            raise InvalidStoragePathError("Resolved path escapes storage root.")
        return target

    def save(self, key: str, content: bytes) -> None:
        destination = self._resolve_path(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            with NamedTemporaryFile(dir=destination.parent, delete=False) as temp_file:
                temp_file.write(content)
                temp_file.flush()
                temp_path = Path(temp_file.name)
            os.replace(temp_path, destination)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def read(self, key: str) -> bytes:
        target = self._resolve_path(key)
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_path(key)
        target.unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        target = self._resolve_path(key)
        return target.is_file()
