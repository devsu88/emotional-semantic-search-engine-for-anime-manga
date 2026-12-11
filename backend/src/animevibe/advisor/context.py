"""The catalog block the advisor reads, rebuilt from the index for every call (spec §5.2)."""

from collections.abc import Sequence
from html import escape

from animevibe.catalog.clean import truncate
from animevibe.catalog.models import Title

SYNOPSIS_CHARS = 900


def _attributes(values: dict[str, object]) -> str:
    """Escaped `name="value"` pairs; missing values are left out."""
    return " ".join(
        f'{name}="{escape(str(value))}"' for name, value in values.items() if value not in (None, "")
    )


def catalog_block(titles: Sequence[Title]) -> str:
    """The titles in page order. Every value is escaped, so a synopsis or review cannot close a tag."""
    lines = ["<catalog>"]
    for rank, title in enumerate(titles, start=1):
        attributes = _attributes(
            {
                "uid": title.uid,
                "rank": rank,
                "title": title.title,
                "year": title.year,
                "episodes": title.episodes,
                "score": title.score,
                "popularity_rank": title.popularity_rank,
                "genres": ", ".join(title.genres),
            }
        )
        lines.append(f"<anime {attributes}>")
        lines.append(f"<synopsis>{escape(truncate(title.synopsis, SYNOPSIS_CHARS))}</synopsis>")
        lines.extend(
            f'<review score="{review.score}">{escape(review.text)}</review>' for review in title.reviews
        )
        lines.append("</anime>")
    lines.append("</catalog>")
    return "\n".join(lines)
