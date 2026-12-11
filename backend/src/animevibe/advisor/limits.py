"""Conversation limits (spec §5.5). The browser keeps the history; the server checks it."""

FOLLOWUPS = 8
"""Follow-up questions per search."""
MAX_MESSAGES = 2 + 2 * FOLLOWUPS
"""The search and its answer, then the follow-ups with their answers: 18."""
FIRST_MESSAGE_MAX_CHARS = 500
FOLLOWUP_MAX_CHARS = 1000
ASSISTANT_MAX_CHARS = 4000
