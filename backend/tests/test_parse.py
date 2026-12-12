"""Parsing of the raw animes.csv fields."""

import pytest

from animevibe.catalog import parse


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("['Comedy', 'Sports']", ("Comedy", "Sports")),
        ("[ 'Drama' ,'Slice of Life' ]", ("Drama", "Slice of Life")),
        ("['Sci-Fi', 'Sci-Fi']", ("Sci-Fi",)),
        ("[]", ()),
        ("", ()),
        (None, ()),
    ],
)
def test_genres_parse_list_literals(raw: str | None, expected: tuple[str, ...]) -> None:
    assert parse.parse_genres(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "Action, Comedy",
        "['Action'",
        '["Action"]',
        "[__import__('os').system('true')]",
        "['Action'] + ['Comedy']",
        "['a\\'b']",
        "[1, 2]",
    ],
)
def test_genres_reject_anything_but_a_list_of_quoted_names(raw: str) -> None:
    with pytest.raises(parse.FieldError):
        parse.parse_genres(raw)


@pytest.mark.parametrize(
    ("aired", "year"),
    [
        ("Oct 14, 2005 to Jan 13, 2006", 2005),
        ("May 15, 1999", 1999),
        ("Apr, 2010", 2010),
        ("2015", 2015),
        ("2009 to 2010", 2009),
        ("Oct 3, 2019 to ?", 2019),
        ("Jan 1, 1917", 1917),
        ("Not available", None),
        ("", None),
        (None, None),
    ],
)
def test_year_is_the_first_year_in_aired(aired: str | None, year: int | None) -> None:
    assert parse.parse_year(aired) == year


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("12.0", 12), ("1.0", 1), ("1818.0", 1818), ("0.0", None), ("2.5", None), ("", None)],
)
def test_episodes(raw: str, expected: int | None) -> None:
    assert parse.parse_episodes(raw) == expected


@pytest.mark.parametrize(("raw", "expected"), [("8.64", 8.64), ("10", 10.0), ("0", None), ("", None)])
def test_score_missing_or_out_of_range_is_none(raw: str, expected: float | None) -> None:
    assert parse.parse_score(raw) == expected


@pytest.mark.parametrize("raw", ["twelve", "12 eps"])
def test_malformed_numbers_raise(raw: str) -> None:
    with pytest.raises(parse.FieldError):
        parse.parse_episodes(raw)
    with pytest.raises(parse.FieldError):
        parse.parse_score(raw)


@pytest.mark.parametrize(("raw", "expected"), [("345", 345), ("345.0", 345), (" 7 ", 7)])
def test_uid_and_popularity(raw: str, expected: int) -> None:
    assert parse.parse_uid(raw) == expected
    assert parse.parse_popularity(raw) == expected


@pytest.mark.parametrize("raw", ["", None, "0", "-3", "1.5", "abc"])
def test_uid_must_be_a_positive_integer(raw: str | None) -> None:
    with pytest.raises(parse.FieldError):
        parse.parse_uid(raw)


def test_members_missing_counts_as_zero() -> None:
    assert parse.parse_members("") == 0
    assert parse.parse_members("212406") == 212406


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "https://cdn.myanimelist.net/images/anime/9/54453.jpg",
            "https://cdn.myanimelist.net/images/anime/9/54453.jpg",
        ),
        ("http://cdn.myanimelist.net/images/anime/9/54453.jpg", None),
        ("https://img.example.com/poster.jpg", None),
        ("https://cdn.myanimelist.net.evil.example/x.jpg", None),
        ("https://cdn.myanimelist.net/images/x.jpg?a=1", None),
        ("javascript:alert(1)", None),
        ('https://cdn.myanimelist.net/x.jpg" onerror="alert(1)', None),
        ("", None),
    ],
)
def test_posters_only_from_the_myanimelist_cdn(raw: str, expected: str | None) -> None:
    assert parse.poster_url(raw) == expected
