"""Offline mode's advisor: a scripted model that cites the first two titles, in the question's language.

It reads the catalog from the instructions, as a real model would, so offline runs exercise the
whole chat path: the request checks, the catalog, the stream and the grounding check. Words arrive
at about a model's pace, so the caret, Stop and the streaming states can be seen and tested end to
end.
"""

import asyncio
import re
from collections.abc import AsyncIterator
from html import unescape

from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from animevibe.config import OFFLINE_CHAT_MODEL

_ANIME = re.compile(r'<anime uid="(\d+)" rank="\d+" title="([^"]*)"[^>]*>\s*<synopsis>([^<]*)</synopsis>')
_SENTENCE = re.compile(r"^.+?[.!?](?=\s|$)", re.S)
_ITALIAN_WORDS = (
    "che chi cosa come qualcosa voglio vorrei cerco mi ti una uno il lo la gli le di del della dei delle "
    "per con non più perché anche molto sono è questo questa quello quella ma o e"
)
_ITALIAN = frozenset(_ITALIAN_WORDS.split())
_ENGLISH_WORDS = (
    "the a an and or but i me my want would like something with that this is are of to for in on "
    "about not more why what which one"
)
_ENGLISH = frozenset(_ENGLISH_WORDS.split())
_WORD = re.compile(r"[^\W\d_]+")

# The pause before each word of a scripted answer. Unit tests set it to 0 (tests/conftest.py).
WORD_DELAY_S = 0.04

_TEXT = {
    "en": {
        "first": "It matches the mood you described: {excerpt}",
        "second": "Another close fit: {excerpt}",
        "followup": "In offline mode I can only point back to the panels: [{title}](#anime-{uid}) is still "
        "the closest match to your search.",
        "note": "*Offline mode: this answer is scripted, not written by a model.*",
        "empty": "There are no titles to talk about yet.",
    },
    "it": {
        "first": "Corrisponde all'atmosfera che hai descritto: {excerpt}",
        "second": "Un'altra scelta vicina: {excerpt}",
        "followup": "In modalità offline posso solo rimandarti ai riquadri: [{title}](#anime-{uid}) resta "
        "il titolo più vicino alla tua ricerca.",
        "note": "*Modalità offline: questa risposta è preimpostata, non scritta da un modello.*",
        "empty": "Non ci sono ancora titoli di cui parlare.",
    },
}


def language(text: str) -> str:
    words = [word.lower() for word in _WORD.findall(text)]
    italian = sum(word in _ITALIAN for word in words)
    english = sum(word in _ENGLISH for word in words)
    return "it" if italian > english else "en"


def _questions(messages: list[ModelMessage]) -> list[str]:
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart) and isinstance(part.content, str)
    ]


def _excerpt(synopsis: str) -> str:
    match = _SENTENCE.match(synopsis.strip())
    return match.group(0) if match else synopsis.strip()


def scripted_answer(messages: list[ModelMessage], instructions: str | None) -> str:
    questions = _questions(messages)
    text = _TEXT[language(questions[-1] if questions else "")]
    titles = [
        (int(uid), unescape(title), unescape(synopsis))
        for uid, title, synopsis in _ANIME.findall(instructions or "")
    ]
    if not titles:
        return text["empty"]
    if len(questions) > 1:
        uid, title, _ = titles[0]
        return text["followup"].format(title=title, uid=uid)
    sections = [
        f"### [{title}](#anime-{uid})\n{text[key].format(excerpt=_excerpt(synopsis))}"
        for (uid, title, synopsis), key in zip(titles[:2], ("first", "second"), strict=False)
    ]
    return "\n\n".join([*sections, text["note"]])


async def _stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str]:
    answer = scripted_answer(messages, info.instructions)
    for word in re.findall(r"\S+\s*", answer):
        await asyncio.sleep(WORD_DELAY_S)
        yield word


def scripted_model() -> FunctionModel:
    return FunctionModel(stream_function=_stream, model_name=OFFLINE_CHAT_MODEL)
