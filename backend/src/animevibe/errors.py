"""Errors the API turns into `{"detail": {"code", "message"}}` responses (spec §6).

Messages are shown to the user: they never carry provider details, request text or the key.
"""

from collections.abc import Mapping
from typing import ClassVar


class AppError(Exception):
    code: ClassVar[str] = "internal"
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
    default_message = "There is no search index yet. Build it with: make ingest"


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
