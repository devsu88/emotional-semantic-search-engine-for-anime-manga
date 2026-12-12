"""Every error leaves the API as `{"detail": {"code", "message"}}` (spec §6)."""

from collections.abc import Mapping, Sequence
from typing import Any, cast

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException

from animevibe.api.schemas import ErrorResponse
from animevibe.errors import AppError, ConversationLimitError, ErrorCode, RequestInvalidError
from animevibe.logging import note

log = structlog.get_logger()

VALIDATION_ERRORS_SHOWN = 3
CHAT_PATH = "/api/chat"
MAX_BODY_BYTES = 64 * 1024
"""Spec §5.5. The router enforces it on streamed bodies, the request middleware on declared ones."""
_HTTP_CODES: dict[int, ErrorCode] = {404: "not_found", 405: "method_not_allowed"}

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse, "description": "Invalid request (`validation`, `conversation_limit`)"},
    502: {"model": ErrorResponse, "description": "The model provider failed (`upstream_error`)"},
    503: {
        "model": ErrorResponse,
        "description": "No usable index, or the provider is rate limited "
        "(`index_missing`, `index_model_mismatch`, `upstream_rate_limited`)",
    },
}
"""The documented errors of the routes that call the index or a model."""


def error_response(
    code: ErrorCode, message: str, status: int, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    note(error=code)
    return JSONResponse({"detail": {"code": code, "message": message}}, status_code=status, headers=headers)


def body_too_large(path: str) -> JSONResponse:
    """422 for a body over MAX_BODY_BYTES: `conversation_limit` on chat, `validation` elsewhere."""
    error = ConversationLimitError if path == CHAT_PATH else RequestInvalidError
    return error_response(error.code, f"The request body is over {MAX_BODY_BYTES // 1024} KB.", 422)


def describe_validation(errors: Sequence[Any]) -> str:
    """Where and what, never the rejected value: it may be the user's own text."""
    parts = []
    for error in errors[:VALIDATION_ERRORS_SHOWN]:
        location = [str(part) for part in error.get("loc", ()) if part != "body"]
        if error.get("type") == "json_invalid":
            parts.append("The body is not valid JSON")
            continue
        message = str(error.get("msg", "invalid")).removeprefix("Value error, ")
        parts.append(f"{'.'.join(location)}: {message}" if location else message)
    if len(errors) > VALIDATION_ERRORS_SHOWN:
        parts.append(f"and {len(errors) - VALIDATION_ERRORS_SHOWN} more")
    return "; ".join(parts) or RequestInvalidError.default_message


# Starlette picks the handler by exception type, so each handler knows what it receives.


async def _app_error(_: Request, exc: Exception) -> Response:
    error = cast("AppError", exc)
    return error_response(error.code, error.message, error.status, error.headers)


async def _validation_error(_: Request, exc: Exception) -> Response:
    errors = cast("RequestValidationError", exc).errors()
    return error_response("validation", describe_validation(errors), 422)


async def _http_error(request: Request, exc: Exception) -> Response:
    error = cast("HTTPException", exc)
    if not request.url.path.startswith("/api/"):
        return PlainTextResponse(str(error.detail), status_code=error.status_code, headers=error.headers)
    if error.status_code == 413:
        return body_too_large(request.url.path)
    fallback: ErrorCode = "validation" if error.status_code < 500 else "internal"
    code = _HTTP_CODES.get(error.status_code, fallback)
    return error_response(code, str(error.detail), error.status_code, error.headers)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
