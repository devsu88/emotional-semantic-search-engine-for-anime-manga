"""Catalog cleaning: text rules, review selection, and the whole pass over the invented fixtures."""

from pathlib import Path

import pytest

from animevibe.catalog import clean
from animevibe.catalog.models import Title
from animevibe.catalog.source import SourceError, read_animes, read_reviews


@pytest.fixture(scope="module")
def catalog(fixtures_dir: Path) -> clean.Catalog:
    return clean.build_catalog(read_animes(fixtures_dir), read_reviews(fixtures_dir))


def by_uid(catalog: clean.Catalog, uid: int) -> Title:
    return next(title for title in catalog.titles if title.uid == uid)


def test_synopsis_cleaning_drops_notes_markup_and_links() -> None:
    raw = (
        "A &quot;quiet&quot; <i>story</i>  about\r\n \r\nrain. More at https://example.com/x \r\n \r\n"
        "(Source: ANN)\r\n \r\n[Written by MAL Rewrite]"
    )
    assert clean.clean_synopsis(raw) == 'A "quiet" story about rain. More at'


def test_synopsis_cleaning_keeps_case_and_unicode() -> None:
    assert clean.clean_synopsis("Mio Arakawa visits Ōarai — café included") == (
        "Mio Arakawa visits Ōarai — café included"
    )


def test_escaped_markup_cannot_survive_as_a_tag() -> None:
    assert (
        clean.clean_synopsis("before &lt;script&gt;alert(1)&lt;/script&gt; after") == "before alert(1) after"
    )


def test_review_cleaning_drops_the_scraped_frame() -> None:
    raw = (
        "\n   \n more pics \n \n Overall \n 8 \n Story \n 8 \n Animation \n 9 \n Sound \n 7 \n Character \n 8"
        " \n Enjoyment \n 8 \n \n    Loved it.\r\n \r\nWould watch again.\n\n \n  Helpful \n  \n "
    )
    assert clean.clean_review(raw) == "Loved it. Would watch again."


def test_review_text_that_mentions_read_more_is_kept() -> None:
    assert clean.clean_review("I need to watch more. Or read more?") == "I need to watch more. Or read more?"


@pytest.mark.parametrize("limit", [20, 35, 350])
def test_truncate_cuts_at_a_word_boundary(limit: int) -> None:
    text = "one two three four five six seven eight nine ten eleven twelve"
    cut = clean.truncate(text, limit)
    assert len(cut) <= limit
    assert cut == text if len(text) <= limit else cut.endswith("…")
    assert text.startswith(cut.removesuffix("…"))
    assert not cut.removesuffix("…").endswith(" ")


def test_truncate_cuts_a_single_long_word() -> None:
    assert clean.truncate("a" * 50, 10) == "a" * 9 + "…"


def test_pick_reviews_takes_highest_median_lowest() -> None:
    candidates = [(1, 6, "c"), (2, 10, "a"), (3, 3, "e"), (4, 8, "b"), (5, 4, "d")]
    assert [(review.score, review.text) for review in clean.pick_reviews(candidates)] == [
        (10, "a"),
        (6, "c"),
        (3, "e"),
    ]


def test_pick_reviews_breaks_ties_by_review_id_and_keeps_short_lists() -> None:
    assert [review.text for review in clean.pick_reviews([(9, 7, "late"), (2, 7, "early")])] == [
        "early",
        "late",
    ]
    assert clean.pick_reviews([]) == ()


def test_fixture_counts(catalog: clean.Catalog) -> None:
    assert len(catalog.titles) == 24
    assert catalog.skipped_titles == {"duplicate": 1, "excluded_genre": 1, "short_synopsis": 1, "bad_row": 1}
    assert catalog.review_count == 21
    assert catalog.skipped_reviews == {"duplicate": 1, "short_review": 1, "other_title": 2, "bad_row": 1}
    assert sum(1 for title in catalog.titles if title.reviews) == 10


def test_titles_are_unique_and_sorted(catalog: clean.Catalog) -> None:
    uids = [title.uid for title in catalog.titles]
    assert uids == sorted(set(uids))


def test_repeated_scrape_keeps_the_row_with_most_members(catalog: clean.Catalog) -> None:
    assert by_uid(catalog, 900016).popularity_rank == 2780


def test_excluded_short_and_broken_titles_are_dropped(catalog: clean.Catalog) -> None:
    uids = {title.uid for title in catalog.titles}
    assert {900025, 900026, 900027}.isdisjoint(uids)
    assert all(clean.EXCLUDED_GENRES.isdisjoint(title.genres) for title in catalog.titles)
    assert all(len(title.synopsis) >= clean.MIN_SYNOPSIS_CHARS for title in catalog.titles)


def test_missing_values_stay_missing(catalog: clean.Catalog) -> None:
    kuma = by_uid(catalog, 900018)
    assert (kuma.year, kuma.episodes, kuma.score, kuma.genres, kuma.image_url) == (None, None, None, (), None)
    platform = by_uid(catalog, 900003)
    assert (platform.year, platform.episodes, platform.score) == (2019, None, None)
    assert by_uid(catalog, 900015).image_url is None


def test_no_boilerplate_survives(catalog: clean.Catalog) -> None:
    texts = [title.synopsis for title in catalog.titles]
    texts += [review.text for title in catalog.titles for review in title.reviews]
    for text in texts:
        for leftover in (
            "[Written by",
            "(Source:",
            "more pics",
            "Helpful",
            "Enjoyment",
            "<",
            "&quot;",
            "http",
        ):
            assert leftover not in text
        assert "  " not in text
        assert text == text.strip()


def test_reviews_are_picked_and_shortened(catalog: clean.Catalog) -> None:
    assert [review.score for review in by_uid(catalog, 900001).reviews] == [10, 6, 3]
    letters = by_uid(catalog, 900007).reviews
    assert [review.score for review in letters] == [10, 7, 5]
    crimson = by_uid(catalog, 900004).reviews
    assert crimson[0].score == 10
    assert crimson[0].text.endswith("…")
    assert all(
        len(review.text) <= clean.REVIEW_MAX_CHARS for title in catalog.titles for review in title.reviews
    )


def test_source_rejects_files_without_the_expected_columns(tmp_path: Path) -> None:
    (tmp_path / "animes.csv").write_text("uid,name\n1,x\n", encoding="utf-8")
    with pytest.raises(SourceError, match="lacks the columns"):
        list(read_animes(tmp_path))
