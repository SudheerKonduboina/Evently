"""Pure ASGI middleware enforcing bounded request body sizes."""

import json
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import request_id_context

ASGIReceive = Callable[[], Awaitable[dict[str, Any]]]
ASGISend = Callable[[dict[str, Any]], Awaitable[None]]
ASGIApp = Callable[[dict[str, Any], ASGIReceive, ASGISend], Awaitable[None]]


class _PayloadLimitExceeded(StarletteHTTPException):
    """Internal signal raised while streaming oversized request bodies."""

    def __init__(self, limit: int) -> None:
        super().__init__(
            status_code=413,
            detail=f"Request body exceeds maximum permitted size of {limit} bytes.",
        )


def _header_value(headers: list[tuple[bytes, bytes]], name: bytes) -> str | None:
    target = name.lower()
    for raw_key, raw_val in headers:
        if raw_key.lower() == target:
            return raw_val.decode("latin-1")
    return None


class RequestSizeLimitMiddleware:
    """Enforce declared and streamed body byte limits without buffering whole payloads."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_json_bytes: int,
        max_multipart_bytes: int,
    ) -> None:
        self._app = app
        self._max_json_bytes = max_json_bytes
        self._max_multipart_bytes = max_multipart_bytes

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: ASGIReceive,
        send: ASGISend,
    ) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        headers: list[tuple[bytes, bytes]] = scope.get("headers", [])
        content_type = (_header_value(headers, b"content-type") or "").lower()
        limit = (
            self._max_multipart_bytes
            if content_type.startswith("multipart/form-data")
            else self._max_json_bytes
        )

        content_length_raw = _header_value(headers, b"content-length")
        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw)
            except ValueError:
                await self._send_too_large(send, limit)
                return
            if content_length > limit:
                await self._send_too_large(send, limit)
                return

        received_bytes = 0
        response_started = False

        async def bounded_receive() -> dict[str, Any]:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > limit:
                    raise _PayloadLimitExceeded(limit)
            return message

        async def tracked_send(message: dict[str, Any]) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self._app(scope, bounded_receive, tracked_send)
        except _PayloadLimitExceeded:
            if not response_started:
                await self._send_too_large(send, limit)

    async def _send_too_large(self, send: ASGISend, limit: int) -> None:
        payload = json.dumps(
            {
                "success": False,
                "error": {
                    "code": "FILE_TOO_LARGE",
                    "message": f"Request body exceeds maximum permitted size of {limit} bytes.",
                    "details": [],
                    "request_id": request_id_context.get(),
                },
            }
        ).encode("utf-8")

        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})
