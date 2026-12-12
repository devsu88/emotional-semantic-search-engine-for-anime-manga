"""Re-ranking of the candidates by similarity, quality and popularity (spec §4.2). Pure."""

from collections.abc import Sequence
from dataclasses import dataclass

from animevibe.catalog.models import Title
from animevibe.index import Candidate

SIMILARITY_WEIGHT = 0.75
QUALITY_WEIGHT = 0.25
CONSTANT_NORM = 0.5
"""What MinMax gives when every value is equal, as in the notebook."""
DEFAULT_POPULARITY = 0.0
"""The slider's default: popularity ignored, which the evals judged better than the notebook's
weights (spec C-8)."""
NOTEBOOK_POPULARITY = 0.6
"""The slider value whose weights are the notebook's 0.3 / 0.1 / 0.6."""


@dataclass(frozen=True, slots=True)
class Ranked:
    title: Title
    similarity: float
    combined: float


def normalize(values: Sequence[float | None]) -> list[float]:
    """MinMax over the present values. A missing value takes no part and gets 0."""
    present = [value for value in values if value is not None]
    low, high = min(present, default=0.0), max(present, default=0.0)
    if high == low:
        return [0.0 if value is None else CONSTANT_NORM for value in values]
    return [0.0 if value is None else (value - low) / (high - low) for value in values]


def rerank(candidates: Sequence[Candidate], popularity: float) -> list[Ranked]:
    """Order candidates for a slider value in [-1, 1]: +1 mainstream, 0 ignore popularity, -1 hidden gems.

    combined = (1 - a)(0.75 sim + 0.25 quality) + a pop, with a = |s|, and pop the normalized
    popularity (s >= 0) or its complement (s < 0). At s = +0.6 the weights are the notebook's
    0.3 / 0.1 / 0.6. Ties go to the more similar title, then to the lower uid.
    """
    slider = min(1.0, max(-1.0, popularity))
    weight = abs(slider)
    similarity = normalize([candidate.similarity for candidate in candidates])
    quality = normalize([candidate.title.score for candidate in candidates])
    popular = [1.0 - value for value in normalize([float(c.title.popularity_rank) for c in candidates])]
    ranked = [
        Ranked(
            title=candidate.title,
            similarity=candidate.similarity,
            combined=(1.0 - weight) * (SIMILARITY_WEIGHT * sim + QUALITY_WEIGHT * qual)
            + weight * (pop if slider >= 0 else 1.0 - pop),
        )
        for candidate, sim, qual, pop in zip(candidates, similarity, quality, popular, strict=True)
    ]
    return sorted(ranked, key=lambda item: (-item.combined, -item.similarity, item.title.uid))
