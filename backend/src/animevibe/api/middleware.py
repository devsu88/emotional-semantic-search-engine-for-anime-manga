"""Request id, security headers, one log line per request, and the last-resort 500 (spec §6, §8, §9)."""

import time
import uuid
from typing import Any

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from animevibe.api.errors import MAX_BODY_BYTES, body_too_large
from animevibe.errors import AppError
from animevibe.logging import end_request, start_request

log = structlog.get_logger()

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' https://cdn.myanimelist.net data:; connect-src 'self'; "
    "font-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}
REQUEST_ID_HEADER = "X-Request-ID"


def _declared_too_large(scope: Scope) -> bool:
    """An /api request whose Content-Length is over the limit is answered before its body is read."""
    if not scope["path"].startswith("/api/"):
        return False
    declared = Headers(scope=scope).get("content-length", "")
    return declared.isdigit() and int(declared) > MAX_BODY_BYTES


class RequestMiddleware:
    """Wraps every HTTP request, including static files and errors.

    It sits inside Starlette's ServerErrorMiddleware, whose 500 would bypass these headers, so it
    answers unhandled exceptions itself.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        fields: dict[str, Any] = {}
        status = 500
        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status = message["status"]
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
                headers[REQUEST_ID_HEADER] = request_id
            await send(message)

        token = start_request(fields)
        with structlog.contextvars.bound_contextvars(request_id=request_id):
            try:
                if _declared_too_large(scope):
                    await body_too_large(scope["path"])(scope, receive, send_with_headers)
                else:
                    await self.app(scope, receive, send_with_headers)
            except Exception:
                log.exception("unhandled_error", path=scope["path"])
                if not response_started:
                    error = AppError()
                    body = {"detail": {"code": error.code, "message": error.message}}
                    await JSONResponse(body, status_code=error.status)(scope, receive, send_with_headers)
            finally:
                end_request(token)
                route = getattr(scope.get("route"), "path", None)
                api = scope["path"].startswith("/api/")
                (log.info if api else log.debug)(
                    "request",
                    method=scope["method"],
                    route=route or ("unmatched" if api else "static"),
                    status=status,
                    duration_ms=round((time.perf_counter() - started) * 1000),
                    **fields,
                )
