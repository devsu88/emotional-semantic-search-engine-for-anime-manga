"""structlog JSON lines on stdout, one per request (spec §9).

Never log the key, the query or the messages (NFR-4). Tracebacks leave out local variables, which
could hold any of them.
"""

import logging
import sys
from contextvars import ContextVar
from typing import Any

import structlog
from structlog.tracebacks import ExceptionDictTransformer

_request_fields: ContextVar[dict[str, Any] | None] = ContextVar("request_fields", default=None)


class _StdoutHandler(logging.Handler):
    """Standard-library records (uvicorn, Chroma) as JSON on whatever sys.stdout is at the time."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            sys.stdout.write(self.format(record) + "\n")
        except Exception:  # logging must never raise
            self.handleError(record)


def configure_logging(level: str = "INFO") -> None:
    numeric = logging.getLevelNamesMapping().get(level.upper(), logging.INFO)
    shared: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    tracebacks = structlog.processors.ExceptionRenderer(ExceptionDictTransformer(show_locals=False))
    structlog.configure(
        processors=[*shared, tracebacks, structlog.processors.JSONRenderer()],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )
    root = logging.getLogger()
    if not any(isinstance(handler, _StdoutHandler) for handler in root.handlers):
        handler = _StdoutHandler()
        handler.setFormatter(
            structlog.stdlib.ProcessorFormatter(
                foreign_pre_chain=[*shared, structlog.stdlib.add_logger_name],
                processors=[
                    structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                    tracebacks,
                    structlog.processors.JSONRenderer(),
                ],
            )
        )
        root.addHandler(handler)
    # Third-party INFO chatter stays out; our own loggers follow `level`.
    root.setLevel(max(numeric, logging.WARNING))


def start_request(fields: dict[str, Any]) -> object:
    """Collect this request's log fields in `fields`; returns a token for `end_request`."""
    return _request_fields.set(fields)


def end_request(token: object) -> None:
    _request_fields.reset(token)  # ty: ignore[invalid-argument-type]


def note(**fields: Any) -> None:
    """Add fields to the current request's log line. Never pass request or message text."""
    current = _request_fields.get()
    if current is not None:
        current.update(fields)
