"""Conversation limits (spec §5.5). The browser keeps the history; the server checks it on every call."""

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic_ai.ui.vercel_ai.request_types import TextUIPart, UIMessage

from animevibe.errors import ConversationLimitError, RequestInvalidError

FOLLOWUPS = 8
"""Follow-up questions per search."""
MAX_MESSAGES = 2 + 2 * FOLLOWUPS
"""The search and its answer, then the follow-ups with their answers: 18."""
FIRST_MESSAGE_MAX_CHARS = 500
FOLLOWUP_MAX_CHARS = 1000
ASSISTANT_MAX_CHARS = 4000
MAX_UIDS = 10
ALLOWED_PARTS = frozenset({"text", "step-start"})
"""The AI SDK adds `step-start` parts to the assistant messages it sends back."""


def without_system_messages(messages: Sequence[UIMessage]) -> list[UIMessage]:
    """The instructions come from the server only: system messages from the browser are dropped."""
    return [message for message in messages if message.role != "system"]


def _text(message: UIMessage) -> str:
    return "".join(part.text for part in message.parts if isinstance(part, TextUIPart))


def check_conversation(messages: Sequence[UIMessage]) -> None:
    """Raise ConversationLimitError for a conversation over a §5.5 limit."""
    if not messages or messages[-1].role != "user":
        msg = "messages: the conversation must end with a question from the user"
        raise RequestInvalidError(msg)
    if len(messages) > MAX_MESSAGES:
        msg = f"This conversation has reached {FOLLOWUPS} follow-up questions: start a new search."
        raise ConversationLimitError(msg)
    questions = 0
    for message in messages:
        if any(part.type not in ALLOWED_PARTS for part in message.parts):
            msg = "Only text messages are accepted."
            raise ConversationLimitError(msg)
        length = len(_text(message))
        if message.role == "user":
            limit = FIRST_MESSAGE_MAX_CHARS if questions == 0 else FOLLOWUP_MAX_CHARS
            questions += 1
            if length > limit:
                msg = f"A question can be at most {limit} characters long."
                raise ConversationLimitError(msg)
        elif length > ASSISTANT_MAX_CHARS:
            msg = f"An answer in the history is over {ASSISTANT_MAX_CHARS} characters: start a new search."
            raise ConversationLimitError(msg)


def check_uids(extra: Mapping[str, Any] | None) -> list[int]:
    """The `uids` of the panels on the page: 1 to 10 distinct positive integers, in page order."""
    uids = (extra or {}).get("uids")
    if (
        not isinstance(uids, list)
        or not 1 <= len(uids) <= MAX_UIDS
        or not all(isinstance(uid, int) and not isinstance(uid, bool) and uid > 0 for uid in uids)
        or len(set(uids)) != len(uids)
    ):
        msg = f"uids: send the uids of the panels on the page, 1 to {MAX_UIDS} distinct positive integers"
        raise RequestInvalidError(msg)
    return uids
