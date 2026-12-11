"""The grounding check (spec §5.4): which titles an answer cites, and whether it may cite them."""

import re
from collections.abc import Collection
from dataclasses import dataclass

FIRST_ANSWER_CITATIONS = range(2, 4)
"""A first answer recommends 2 or 3 titles."""
_LINK = re.compile(r"#anime-(\d+)")


def cited_uids(text: str) -> list[int]:
    """The uids of the `#anime-<uid>` links in an answer, in order of first appearance."""
    return list(dict.fromkeys(int(uid) for uid in _LINK.findall(text)))


@dataclass(frozen=True, slots=True)
class Grounding:
    cited: list[int]
    violations: list[int]
    """Cited uids that are not on the page: the browser shows those links as plain text."""
    citation_count_ok: bool
    """False for a first answer that cites fewer than 2 or more than 3 titles."""


def check(text: str, page_uids: Collection[int], *, first_answer: bool) -> Grounding:
    cited = cited_uids(text)
    return Grounding(
        cited=cited,
        violations=[uid for uid in cited if uid not in page_uids],
        citation_count_ok=not first_answer or len(cited) in FIRST_ANSWER_CITATIONS,
    )
