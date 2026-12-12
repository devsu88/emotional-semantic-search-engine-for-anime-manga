"""`make eval`: run the golden set on an index build and score it against spec §10.2.

  retrieval   search, mood and the judge's verdict on each result (step 1: one run per embedding
              candidate, each on its own build: `make ingest ARGS="--embedding-model … --no-swap"`)
  advisor     search, then the advisor's first answer and the judge's score (step 2: one run per
              chat candidate, on the chosen build)

Metrics, gates and per-case scores go to evals/results/ (committed: uids and numbers, no
MyAnimeList text). Full pages, answers and judge notes go to evals/runs/ (not committed).
"""

import argparse
import asyncio
import contextlib
import json
import re
import shutil
import sys
import tempfile
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator

from animevibe import embeddings, index
from animevibe.advisor.agent import PROMPT_VERSION, aclose, make_agent
from animevibe.catalog import ingest
from animevibe.config import OFFLINE_EMBEDDING_MODEL, Settings
from animevibe.ranking import DEFAULT_POPULARITY
from evals import golden
from evals.evaluators import (
    ADVISOR_GATES,
    RETRIEVAL_GATES,
    AnswerLanguage,
    Explanation,
    Grounded,
    MoodMatches,
    Picks,
    Precision,
    advisor_metrics,
    calibrate,
    gate_report,
    retrieval_metrics,
)
from evals.golden import Expected, GoldenCase, Inputs
from evals.judge import JUDGE_VERSION, Judge, openrouter_judge, stand_in_judge
from evals.tasks import AdvisorOutput, Bench, RetrievalOutput

EVALS_DIR = Path(__file__).resolve().parent
RESULTS_DIR = EVALS_DIR / "results"
RUNS_DIR = EVALS_DIR / "runs"
WARM_UP_QUERY = "a warm-up request that opens the connection"
"""Searched once before the cases, so the first case does not pay for the connection."""


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="make eval ARGS=", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    steps = parser.add_subparsers(dest="step", required=True)
    for step in ("retrieval", "advisor"):
        sub = steps.add_parser(step)
        sub.add_argument("--build", type=Path, help="an index build (default: data/index/current)")
        sub.add_argument("--cases", help="comma-separated case names (default: the whole golden set)")
        sub.add_argument("--judge-model", help="override ANIMEVIBE_JUDGE_MODEL")
        sub.add_argument(
            "--popularity",
            type=float,
            default=DEFAULT_POPULARITY,
            help="the slider for the cases that do not set it (default %(default)s)",
        )
        sub.add_argument(
            "--offline",
            action="store_true",
            help="invented catalog, local embedder, scripted advisor and a stand-in judge: no key, no cost",
        )
        sub.add_argument("--out", type=Path, help="write both files here instead")
        if step == "advisor":
            sub.add_argument("--chat-model", help="override ANIMEVIBE_CHAT_MODEL")
    args = parser.parse_args(argv)
    if not -1 <= args.popularity <= 1:
        parser.error("--popularity must be between -1 and 1")
    return args


@contextlib.asynccontextmanager
async def build_dir(args: argparse.Namespace, settings: Settings) -> AsyncGenerator[Path]:
    """The build to evaluate; offline, a fixture build in a temporary directory."""
    if not args.offline:
        yield (args.build or settings.index_dir / index.CURRENT_LINK).resolve()
        return
    scratch = Path(tempfile.mkdtemp(prefix="animevibe-eval-"))
    try:
        await ingest.build_index(
            source=ingest.fixtures_source(settings.fixtures_dir),
            index_dir=scratch,
            embedder=embeddings.HashingEmbedder(),
        )
        yield (scratch / index.CURRENT_LINK).resolve()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def embedder_for(model: str, settings: Settings) -> embeddings.Embedder:
    if model == OFFLINE_EMBEDDING_MODEL:
        return embeddings.HashingEmbedder()
    return embeddings.OpenRouterEmbedder(
        model,
        api_key=settings.api_key(),
        base_url=settings.openrouter_base_url,
        max_retries=embeddings.INTERACTIVE_RETRIES,
        data_collection=settings.data_collection_for(model),
    )


@dataclass(frozen=True, slots=True)
class Files:
    results: Path
    runs: Path


def files_for(args: argparse.Namespace, models: str) -> Files:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H%MZ")
    stem = f"{stamp}-{args.step}-{re.sub(r'[^\w.-]+', '-', models)}"
    if args.popularity != DEFAULT_POPULARITY:
        stem += f"-popularity{args.popularity:+g}"
    if args.out is not None:
        return Files(args.out / f"{stem}.json", args.out / f"{stem}.jsonl")
    # An offline run measures nothing worth keeping: both files go where git does not look.
    results_dir = RUNS_DIR if args.offline else RESULTS_DIR
    return Files(results_dir / f"{stem}.json", RUNS_DIR / f"{stem}.jsonl")


def retrieval_case(name: str, expected: Expected, output: RetrievalOutput) -> dict[str, object]:
    return {
        "name": name,
        "language": expected.language,
        "mood_expected": expected.mood,
        "mood": output.page.mood,
        "uids": output.page.uids,
        "fits": output.fits,
        "precision": output.precision,
        "search_ms": output.page.search_ms,
    }


def advisor_case(name: str, expected: Expected, output: AdvisorOutput) -> dict[str, object]:
    return {
        "name": name,
        "uids": output.page.uids,
        "cited": output.cited,
        "violations": output.violations,
        "picks_ok": output.citation_count_ok,
        "language_expected": expected.language,
        "language": output.verdict.language,
        "score": output.verdict.score,
        "unlinked_titles": len(output.verdict.unlinked_titles),
        "first_token_ms": output.first_token_ms,
        "answer_ms": output.answer_ms,
        "cost_usd": output.cost_usd,
        "tokens": {
            "input": output.input_tokens,
            "cache_read": output.cache_read_tokens,
            "output": output.output_tokens,
        },
    }


def print_gates(gates: list[dict[str, object]], files: Files) -> None:
    print()
    for gate in gates:
        value = gate["value"]
        shown = "—" if value is None else f"{value:.3g}" if isinstance(value, float) else str(value)
        passed = gate["pass"]
        verdict = "n/a" if passed is None else "pass" if passed else "FAIL"
        print(f"  {gate['metric']:<20} {shown:>8}   {gate['rule']:<8} {verdict}")
    print(f"\nResults: {files.results}\nFull run: {files.runs}")


async def evaluate(args: argparse.Namespace) -> int:
    settings = Settings(_env_file=None, offline=True) if args.offline else Settings()
    if args.step == "advisor" and args.chat_model:
        settings = settings.model_copy(update={"chat_model": args.chat_model})
    golden_set = golden.load()
    cases = golden.select(golden_set.cases, args.cases)
    async with build_dir(args, settings) as build:
        manifest = index.read_manifest(build)
        if manifest is None:
            print(f"No index build at {build}: run make ingest first.", file=sys.stderr)
            return 2
        model = manifest.embedding_model
        search_index = index.open_build(
            build, embedding_model=model, template_version=embeddings.template_version(model)
        )
        if search_index.status is not index.IndexStatus.READY:
            search_index.close()
            print(f"The build at {build} cannot be searched: {search_index.status.value}.", file=sys.stderr)
            return 2
        judge_model = args.judge_model or settings.judge_model
        bench = Bench(
            search_index=search_index,
            embedder=embedder_for(model, settings),
            judge=Judge(stand_in_judge() if args.offline else openrouter_judge(settings, judge_model)),
            popularity=args.popularity,
            agent=make_agent(settings) if args.step == "advisor" else None,
        )
        try:
            await bench.page(Inputs(query=WARM_UP_QUERY))
            if isinstance(bench.embedder, embeddings.OpenRouterEmbedder) and bench.embedder.pacer is not None:
                # The warm-up took the free tier's turn: wait it out, or the first case is timed waiting.
                await bench.embedder.pacer.settle()
            record: dict[str, Any] = {
                "step": args.step,
                "golden": golden_set.name,
                "cases_run": len(cases),
                "index": {
                    "build": build.name,
                    "embedding_model": model,
                    "template_version": manifest.template_version,
                    "cleaning_version": manifest.cleaning_version,
                    "moods_version": manifest.moods_version,
                    "titles": manifest.catalog.titles,
                    "partial": manifest.partial,
                },
                "popularity_default": args.popularity,
            }
            if args.step == "retrieval":
                record |= await run_retrieval(bench, cases)
                files = files_for(args, model)
            else:
                record |= await run_advisor(bench, cases)
                record["advisor"] = {"model": settings.active_chat_model, "prompt_version": PROMPT_VERSION}
                files = files_for(args, settings.active_chat_model)
            record["judge"] = {
                "model": bench.judge.model_name,
                "version": JUDGE_VERSION,
                "cost_usd": round(bench.judge.cost_usd, 6),
            }
            record["spend_usd"] = round(record.pop("spend_usd") + bench.judge.cost_usd, 6)
        finally:
            search_index.close()
            await bench.embedder.aclose()
            await bench.judge.aclose()
            if bench.agent is not None:
                await aclose(bench.agent)
    runs = record.pop("runs")
    record["run"] = files.results.stem
    files.results.parent.mkdir(parents=True, exist_ok=True)
    files.runs.parent.mkdir(parents=True, exist_ok=True)
    files.results.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    files.runs.write_text(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in runs), encoding="utf-8"
    )
    print_gates(record["gates"], files)
    print(f"Spent: ${record['spend_usd']:.4f}, of which the judge ${record['judge']['cost_usd']:.4f}")
    return 1 if record["failures"] else 0


def _dataset[OutputT](
    name: str, cases: list[GoldenCase], evaluators: Sequence[Evaluator[Inputs, OutputT, Expected]]
) -> Dataset[Inputs, OutputT, Expected]:
    return Dataset[Inputs, OutputT, Expected](
        name=name,
        cases=[Case(name=case.name, inputs=case.inputs, metadata=case.expected) for case in cases],
        evaluators=list(evaluators),
    )


def _runs(report_cases: Sequence[Any]) -> list[dict[str, object]]:
    return [
        {
            "name": case.name,
            "inputs": case.inputs.model_dump(),
            "expected": case.metadata.model_dump() if case.metadata else None,
            "output": case.output.model_dump(mode="json"),
        }
        for case in report_cases
    ]


async def run_retrieval(bench: Bench, cases: list[GoldenCase]) -> dict[str, Any]:
    dataset = _dataset("golden-retrieval", cases, [MoodMatches(), Precision()])
    # One case at a time, as one person searches, so the latencies mean something.
    report = await dataset.evaluate(bench.retrieval, max_concurrency=1, progress=sys.stderr.isatty())
    report.print(include_input=False, include_output=False)
    rows = [(case.name, case.metadata, case.output) for case in report.cases if case.metadata is not None]
    metrics = retrieval_metrics(rows)
    return {
        "metrics": metrics,
        "gates": gate_report(RETRIEVAL_GATES, metrics),
        "mood_calibration": calibrate(
            [(output.page.mood_similarities, expected.mood) for _, expected, output in rows]
        ),
        "failures": [failure.name for failure in report.failures],
        "spend_usd": sum(output.page.embed_cost_usd or 0.0 for _, _, output in rows),
        "cases": [retrieval_case(*row) for row in rows],
        "runs": _runs(report.cases),
    }


async def run_advisor(bench: Bench, cases: list[GoldenCase]) -> dict[str, Any]:
    dataset = _dataset("golden-advisor", cases, [Grounded(), Picks(), AnswerLanguage(), Explanation()])
    report = await dataset.evaluate(bench.advisor, max_concurrency=1, progress=sys.stderr.isatty())
    report.print(include_input=False, include_output=False)
    rows = [(case.name, case.metadata, case.output) for case in report.cases if case.metadata is not None]
    metrics = advisor_metrics(rows)
    return {
        "metrics": metrics,
        "gates": gate_report(ADVISOR_GATES, metrics),
        "failures": [failure.name for failure in report.failures],
        "spend_usd": sum(output.cost_usd or 0.0 for _, _, output in rows),
        "cases": [advisor_case(*row) for row in rows],
        "runs": _runs(report.cases),
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return asyncio.run(evaluate(args))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
