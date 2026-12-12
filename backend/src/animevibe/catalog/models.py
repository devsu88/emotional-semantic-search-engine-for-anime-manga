"""The cleaned catalog records."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Review:
    score: int
    text: str


@dataclass(frozen=True, slots=True)
class Title:
    uid: int
    title: str
    synopsis: str
    genres: tuple[str, ...]
    year: int | None
    episodes: int | None
    score: float | None
    popularity_rank: int
    """MyAnimeList's popularity rank: 1 is the title with the most members."""
    image_url: str | None
    reviews: tuple[Review, ...] = ()

    @property
    def url(self) -> str:
        return f"https://myanimelist.net/anime/{self.uid}"
