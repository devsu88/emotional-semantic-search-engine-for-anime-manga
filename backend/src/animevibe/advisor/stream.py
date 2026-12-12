"""The chat stream: the AI SDK UI message stream v7 from Pydantic AI's adapter, made safe to show.

The stock adapter sends `str(exception)` to the browser when a run fails, which can carry provider
details. Here the error chunk carries only a code (spec §6), and the exception is logged without
its text. Timeouts come from the model settings' deadlines (first token, whole answer) and arrive
here as errors, so the browser offers a retry for them too.
"""

import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Any

import structlog
from pydantic_ai.exceptions import (
    ModelAPIError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelTimeoutError,
    UnexpectedModelBehavior,
)
from pydantic_ai.run import AgentRunResult
from pydantic_ai.ui import UIEventStream
from pydantic_ai.ui.vercel_ai import VercelAIAdapter, VercelAIEventStream
from pydantic_ai.ui.vercel_ai.request_types import RequestData
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, ErrorChunk, TextDeltaChunk

from animevibe.advisor import grounding
from animevibe.advisor.agent import PROMPT_VERSION, AdvisorDeps, reported_cost
from animevibe.errors import StreamErrorCode
from animevibe.logging import note

log = structlog.get_logger()

SDK_VERSION = 7


def stream_error_code(error: BaseException) -> StreamErrorCode:
    if isinstance(error, ModelRequestTimeout | ModelTimeoutError | TimeoutError):
        return "timeout"
    if isinstance(error, ModelRateLimitError) or (
        isinstance(error, ModelHTTPError) and error.status_code == 429
    ):
        return "upstream_rate_limited"
    if isinstance(error, ModelAPIError | UnexpectedModelBehavior):
        return "upstream_error"
    return "internal"


def _log_failure(error: BaseException, code: StreamErrorCode) -> None:
    """The kind of failure, never its text: provider messages can echo the request."""
    note(error=code)
    status = error.status_code if isinstance(error, ModelHTTPError) else None
    if code == "internal":
        log.error("chat_failed", code=code, error_type=type(error).__name__, exc_info=error)
    else:
        log.warning("chat_failed", code=code, error_type=type(error).__name__, provider_status=status)


class AdvisorEventStream(VercelAIEventStream[AdvisorDeps, str]):
    async def on_error(self, error: Exception) -> AsyncIterator[BaseChunk]:
        code = stream_error_code(error)
        _log_failure(error, code)
        async for chunk in super().on_error(error):
            yield ErrorChunk(error_text=code) if isinstance(chunk, ErrorChunk) else chunk


class AdvisorAdapter(VercelAIAdapter[AdvisorDeps, str]):
    def build_event_stream(self) -> UIEventStream[RequestData, BaseChunk, AdvisorDeps, str]:
        return AdvisorEventStream(
            self.run_input,
            accept=self.accept,
            sdk_version=self.sdk_version,
            server_message_id=self.server_message_id,
            manage_system_prompt=self.manage_system_prompt,
        )


def on_complete(
    page_uids: Sequence[int], *, first_answer: bool
) -> Callable[[AgentRunResult[Any]], Awaitable[None]]:
    """Log the answer's grounding, tokens and cost on the request's log line (spec §5.4, §9)."""

    async def record(result: AgentRunResult[Any]) -> None:
        checked = grounding.check(str(result.output), page_uids, first_answer=first_answer)
        usage = result.usage
        details = result.response.provider_details or {}
        note(
            chat_model=result.response.model_name,
            prompt_version=PROMPT_VERSION,
            input_tokens=usage.input_tokens,
            cache_read_tokens=usage.cache_read_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=reported_cost(details),
            finish_reason=result.response.finish_reason,
            cited=checked.cited,
            grounding_violations=checked.violations,
            citation_count_ok=checked.citation_count_ok,
        )
        if checked.violations:
            log.warning("grounding_violation", uids=checked.violations)
        if not checked.citation_count_ok:
            log.warning("first_answer_citations", cited=len(checked.cited))

    return record


async def timed(chunks: AsyncIterator[BaseChunk], started: float) -> AsyncIterator[BaseChunk]:
    """Pass the chunks through, noting when the first text arrived."""
    first = True
    try:
        async for chunk in chunks:
            if first and isinstance(chunk, TextDeltaChunk):
                first = False
                note(first_token_ms=round((time.perf_counter() - started) * 1000))
            yield chunk
    finally:
        # Close the run's stream too when the browser goes away mid-answer.
        close = getattr(chunks, "aclose", None)
        if close is not None:
            await close()
