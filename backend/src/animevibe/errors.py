"""Errors the API turns into `{"detail": {"code", "message"}}` responses (spec §6).

Messages are shown to the user: they never carry provider details, request text or the key.
"""

from collections.abc import Mapping
from typing import ClassVar, Literal

ErrorCode = Literal[
    "validation",
    "conversation_limit",
    "not_found",
    "method_not_allowed",
    "index_missing",
    "index_model_mismatch",
    "upstream_rate_limited",
    "upstream_error",
    "internal",
]
"""Every code an API error body can carry: the spec's table plus two for unknown routes and methods."""

StreamErrorCode = Literal["upstream_rate_limited", "upstream_error", "timeout", "internal"]
"""The text of an `error` chunk when a chat answer fails after its stream has started."""


class AppError(Exception):
    code: ClassVar[ErrorCode] = "internal"
    status: ClassVar[int] = 500
    default_message: ClassVar[str] = "Something went wrong on the server."

    def __init__(self, message: str | None = None, *, headers: Mapping[str, str] | None = None) -> None:
        self.message = message or self.default_message
        self.headers = dict(headers or {})
        super().__init__(self.message)


class RequestInvalidError(AppError):
    code = "validation"
    status = 422
    default_message = "The request is not valid."


class ConversationLimitError(AppError):
    code = "conversation_limit"
    status = 422
    default_message = "The conversation is over its limits: start a new search."


class IndexMissingError(AppError):
    code = "index_missing"
    status = 503
    default_message = "There is no search index yet. Build it with: make ingest, then restart the server."


class IndexModelMismatchError(AppError):
    code = "index_model_mismatch"
    status = 503
    default_message = (
        "The search index was built with another embedding model or template. "
        "Rebuild it with: make ingest, then restart the server."
    )


class UpstreamRateLimitedError(AppError):
    code = "upstream_rate_limited"
    status = 503
    default_message = "The model provider is busy (rate limited). Try again in a moment."

    def __init__(self, retry_after: str | None = None) -> None:
        super().__init__(headers={"Retry-After": retry_after} if retry_after else None)
        self.retry_after = retry_after


class UpstreamError(AppError):
    code = "upstream_error"
    status = 502
    default_message = "The model provider did not answer. Try again."
