"""Case evaluators for pydantic-evals, and the run's metrics against the gates of spec §10.2."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean
from typing import Literal

from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from animevibe.moods import MARGIN, THRESHOLD, Mood, classify
from animevibe.search import RESULTS
from evals.golden import Expected, Inputs
from evals.tasks import AdvisorOutput, RetrievalOutput


@dataclass
class MoodMatches(Evaluator[Inputs, RetrievalOutput, Expected]):
    def evaluate(self, ctx: EvaluatorContext[Inputs, RetrievalOutput, Expected]) -> bool:
        return ctx.metadata is not None and ctx.output.page.mood == ctx.metadata.mood


@dataclass
class Precision(Evaluator[Inputs, RetrievalOutput, Expected]):
    """The share of the ten results that the judge says fit the request."""

    def evaluate(self, ctx: EvaluatorContext[Inputs, RetrievalOutput, Expected]) -> float:
        return ctx.output.precision


@dataclass
class Grounded(Evaluator[Inputs, AdvisorOutput, Expected]):
    """The answer links only titles on the page."""

    def evaluate(self, ctx: EvaluatorContext[Inputs, AdvisorOutput, Expected]) -> bool:
        return not ctx.output.violations


@dataclass
class Picks(Evaluator[Inputs, AdvisorOutput, Expected]):
    """A first answer links 2 or 3 titles."""

    def evaluate(self, ctx: EvaluatorContext[Inputs, AdvisorOutput, Expected]) -> bool:
        return ctx.output.citation_count_ok


@dataclass
class AnswerLanguage(Evaluator[Inputs, AdvisorOutput, Expected]):
    def evaluate(self, ctx: EvaluatorContext[Inputs, AdvisorOutput, Expected]) -> bool:
        return ctx.metadata is not None and ctx.output.verdict.language == ctx.metadata.language


@dataclass
class Explanation(Evaluator[Inputs, AdvisorOutput, Expected]):
    """The judge's score from 1 to 5: picks that fit, and reasons drawn from the synopses."""

    def evaluate(self, ctx: EvaluatorContext[Inputs, AdvisorOutput, Expected]) -> float:
        return float(ctx.output.verdict.score)


@dataclass(frozen=True, slots=True)
class Gate:
    metric: str
    op: Literal[">=", "<="]
    bound: float

    def passes(self, value: float) -> bool:
        return value >= self.bound if self.op == ">=" else value <= self.bound


RETRIEVAL_GATES = (
    Gate("precision_at_10", ">=", 0.70),
    Gate("language_stability", ">=", 0.5),
    Gate("notebook_parity", ">=", 3),
    Gate("mood_accuracy", ">=", 0.75),
    Gate("search_ms_p95", "<=", 2000),
)
ADVISOR_GATES = (
    Gate("grounding", ">=", 1.0),
    Gate("picks", ">=", 1.0),
    Gate("language", ">=", 1.0),
    Gate("explanations", ">=", 4.0),
    Gate("first_token_ms_p95", "<=", 3000),
    Gate("cost_usd_mean", "<=", 0.01),
)

THRESHOLDS = tuple(round(0.20 + step / 100, 2) for step in range(51))
"""The values of τ tried by the calibration: 0.20 to 0.70."""
MARGINS = (0.0, 0.01, 0.02, 0.03, 0.05)


def overlap(first: Sequence[int], second: Sequence[int]) -> int:
    """How many uids two top-ten lists share."""
    return len(set(first[:RESULTS]) & set(second[:RESULTS]))


def p95(values: Sequence[float]) -> float | None:
    """The 95th percentile by nearest rank, or None without values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(math.ceil(0.95 * len(ordered)) - 1, 0)]


def _mean(values: Sequence[float]) -> float | None:
    return fmean(values) if values else None


Row = tuple[str, Expected, RetrievalOutput]
AdvisorRow = tuple[str, Expected, AdvisorOutput]


def retrieval_metrics(rows: Sequence[Row]) -> dict[str, float | None]:
    uids = {name: output.page.uids for name, _, output in rows}
    pairs = {
        tuple(sorted((name, expected.twin)))
        for name, expected, _ in rows
        if expected.twin is not None and expected.twin in uids
    }
    parity = [
        overlap(output.notebook_uids, expected.notebook_top10)
        for _, expected, output in rows
        if expected.notebook_top10 is not None
    ]
    costs = [output.page.embed_cost_usd for _, _, output in rows if output.page.embed_cost_usd is not None]
    return {
        "precision_at_10": _mean([output.precision for _, _, output in rows]),
        "language_stability": _mean([overlap(uids[a], uids[b]) / RESULTS for a, b in pairs]),
        "notebook_parity": parity[0] if parity else None,
        "mood_accuracy": _mean([float(output.page.mood == expected.mood) for _, expected, output in rows]),
        "search_ms_p95": p95([output.page.search_ms for _, _, output in rows]),
        "embed_cost_usd_mean": _mean(costs),
    }


def advisor_metrics(rows: Sequence[AdvisorRow]) -> dict[str, float | None]:
    outputs = [output for _, _, output in rows]
    first_tokens = [output.first_token_ms for output in outputs if output.first_token_ms is not None]
    costs = [cost for output in outputs if (cost := output.cost_usd) is not None]
    return {
        "grounding": _mean([float(not output.violations) for output in outputs]),
        "picks": _mean([float(output.citation_count_ok) for output in outputs]),
        "language": _mean(
            [float(output.verdict.language == expected.language) for _, expected, output in rows]
        ),
        "explanations": _mean([float(output.verdict.score) for output in outputs]),
        "unlinked_titles": float(sum(len(output.verdict.unlinked_titles) for output in outputs)),
        "first_token_ms_p95": p95(first_tokens),
        "answer_ms_p95": p95([output.answer_ms for output in outputs]),
        "cost_usd_mean": _mean(costs),
    }


def gate_report(gates: Sequence[Gate], metrics: Mapping[str, float | None]) -> list[dict[str, object]]:
    """Each gate with its value; `pass` is None when the run could not measure it (a subset of cases,
    or a provider that did not report the cost)."""
    report: list[dict[str, object]] = []
    for gate in gates:
        value = metrics.get(gate.metric)
        passed = None if value is None else gate.passes(value)
        report.append(
            {"metric": gate.metric, "value": value, "rule": f"{gate.op} {gate.bound:g}", "pass": passed}
        )
    return report


def calibrate(samples: Sequence[tuple[Mapping[str, float], Mood]]) -> dict[str, object]:
    """Mood accuracy at the current τ and margin, and the τ range that does best (spec §4.4).

    `samples` holds, per case, the closest prototype's similarity for each mood and the expected
    mood. The best margin is the one nearest the current margin among those reaching the best
    accuracy; `thresholds` lists every τ that reaches it at that margin.
    """

    def accuracy(threshold: float, margin: float) -> float:
        return fmean(float(classify(sims.items(), threshold, margin) == mood) for sims, mood in samples)

    current = accuracy(THRESHOLD, MARGIN)
    grid = {
        (threshold, margin): accuracy(threshold, margin) for margin in MARGINS for threshold in THRESHOLDS
    }
    best = max(grid.values())
    margin = min(
        (margin for (_, margin), value in grid.items() if value == best),
        key=lambda candidate: abs(candidate - MARGIN),
    )
    thresholds = [threshold for (threshold, at), value in grid.items() if at == margin and value == best]
    return {
        "current": {"threshold": THRESHOLD, "margin": MARGIN, "accuracy": current},
        "best": {"accuracy": best, "margin": margin, "thresholds": sorted(thresholds)},
    }
