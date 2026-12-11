"""The golden set (spec §10.2): what each case asks, and what a good page and answer look like."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic_evals import Dataset

from animevibe.moods import Mood
from animevibe.search import RESULTS

GOLDEN_FILE = Path(__file__).with_name("golden.yaml")
DEFAULT_POPULARITY = 0.6
"""The slider's default (spec C-8), for the cases that do not set one."""

Language = Literal["en", "it"]


class Inputs(BaseModel):
    """What the person does: a request, and maybe a move of the popularity slider."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    query: str = Field(min_length=3, max_length=500)
    popularity: float | None = Field(default=None, ge=-1, le=1)
    """None: the run's default slider position."""


class Expected(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    language: Language
    mood: Mood
    twin: str | None = None
    """The case with the same request in the other language (language stability)."""
    notebook_top10: tuple[int, ...] | None = None
    """The uids of the notebook's saved top ten for this request, at +0.6 (notebook parity)."""


@dataclass(frozen=True, slots=True)
class GoldenCase:
    name: str
    inputs: Inputs
    expected: Expected


@dataclass(frozen=True, slots=True)
class GoldenSet:
    name: str
    """Recorded with every run: runs on different sets do not compare."""
    cases: list[GoldenCase]


def load(path: Path = GOLDEN_FILE) -> GoldenSet:
    dataset = Dataset[Inputs, None, Expected].from_file(path)
    cases: list[GoldenCase] = []
    for case in dataset.cases:
        if case.name is None or case.metadata is None:
            msg = f"{path.name}: every case needs a name and metadata"
            raise ValueError(msg)
        cases.append(GoldenCase(case.name, case.inputs, case.metadata))
    check(cases)
    return GoldenSet(dataset.name, cases)


def check(cases: list[GoldenCase]) -> None:
    """Names are unique, twins name each other across languages, a notebook top ten has ten uids."""
    by_name = {case.name: case for case in cases}
    if len(by_name) != len(cases):
        msg = "golden cases need unique names"
        raise ValueError(msg)
    for case in cases:
        twin_name = case.expected.twin
        if twin_name is not None:
            twin = by_name.get(twin_name)
            if (
                twin is None
                or twin.expected.twin != case.name
                or twin.expected.language == case.expected.language
            ):
                msg = f"{case.name}: its twin must be a case in the other language that names it back"
                raise ValueError(msg)
        top = case.expected.notebook_top10
        if top is not None and len(set(top)) != RESULTS:
            msg = f"{case.name}: notebook_top10 needs {RESULTS} distinct uids"
            raise ValueError(msg)


def select(cases: list[GoldenCase], names: str | None) -> list[GoldenCase]:
    """The cases named in a comma-separated list, in golden-set order; all of them for None."""
    if not names:
        return cases
    wanted = {name.strip() for name in names.split(",") if name.strip()}
    unknown = wanted - {case.name for case in cases}
    if unknown:
        msg = f"unknown cases: {', '.join(sorted(unknown))}"
        raise ValueError(msg)
    return [case for case in cases if case.name in wanted]
