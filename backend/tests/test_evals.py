"""The eval harness (spec §10.2) without a key: the golden set, the metrics, and dry runs of both steps."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from animevibe.advisor.agent import PROMPT_VERSION
from animevibe.advisor.context import catalog_block
from animevibe.catalog.models import Review, Title
from animevibe.config import OFFLINE_CHAT_MODEL
from animevibe.embeddings import HashingEmbedder
from animevibe.index import SearchIndex
from animevibe.moods import MARGIN, THRESHOLD, Mood
from animevibe.ranking import NOTEBOOK_POPULARITY
from animevibe.search import Filters, search
from evals import golden, judge, run
from evals.evaluators import Gate, calibrate, gate_report, overlap, p95
from evals.golden import Inputs
from evals.tasks import Bench


def test_the_golden_set_is_the_one_of_the_spec() -> None:
    golden_set = golden.load()
    cases = golden_set.cases
    assert golden_set.name == "golden-v1"
    assert len(cases) == 19
    assert sum(case.expected.language == "it" for case in cases) == 6
    assert sum(case.expected.twin is not None for case in cases) == 12
    [notebook] = [case for case in cases if case.expected.notebook_top10 is not None]
    assert notebook.name == "notebook-tearjerker"
    assert {case.name: case.inputs.popularity for case in cases if case.inputs.popularity is not None} == {
        "like-your-name": -0.6
    }


def test_a_twin_must_name_its_twin_back() -> None:
    cases = golden.load().cases
    first = cases[0]
    broken = [replace(first, expected=first.expected.model_copy(update={"twin": "heist"})), *cases[1:]]
    with pytest.raises(ValueError, match="twin"):
        golden.check(broken)


def test_select_keeps_the_golden_order_and_refuses_unknown_names() -> None:
    cases = golden.load().cases
    assert [case.name for case in golden.select(cases, "heist, notebook-epic")] == ["notebook-epic", "heist"]
    assert golden.select(cases, None) == cases
    with pytest.raises(ValueError, match="nope"):
        golden.select(cases, "heist,nope")


def test_overlap_p95_and_gates() -> None:
    assert overlap([1, 2, 3], [3, 2, 9]) == 2
    assert p95([]) is None
    assert p95([7]) == 7
    assert p95(list(range(1, 21))) == 19
    assert Gate("precision", ">=", 0.7).passes(0.7)
    assert not Gate("latency", "<=", 2000).passes(2001)
    unmeasured = gate_report([Gate("parity", ">=", 3)], {"parity": None})
    assert unmeasured == [{"metric": "parity", "value": None, "rule": ">= 3", "pass": None}]


def test_calibration_finds_every_threshold_that_classifies_best() -> None:
    samples: list[tuple[dict[str, float], Mood]] = [
        ({"epic": 0.45, "dark": 0.30}, "epic"),
        ({"cozy": 0.38, "lighthearted": 0.30}, "cozy"),
        ({"dark": 0.33, "epic": 0.20}, "neutral"),
    ]
    calibration = calibrate(samples)
    # Below 0.34 the third case comes out dark, as at the current τ; from 0.34 to 0.38 all three are right.
    assert calibration["current"] == {
        "threshold": THRESHOLD,
        "margin": MARGIN,
        "accuracy": pytest.approx(2 / 3),
    }
    assert calibration["best"] == {
        "accuracy": 1.0,
        "margin": MARGIN,
        "thresholds": [0.34, 0.35, 0.36, 0.37, 0.38],
    }


def _results(out: Path) -> tuple[dict, str, list[dict]]:
    [results_file] = out.glob("*.json")
    [runs_file] = out.glob("*.jsonl")
    text = results_file.read_text(encoding="utf-8")
    runs = [json.loads(line) for line in runs_file.read_text(encoding="utf-8").splitlines()]
    return json.loads(text), text, runs


def test_a_dry_retrieval_run_keeps_catalog_text_out_of_the_results(tmp_path: Path) -> None:
    assert run.main(["retrieval", "--offline", "--out", str(tmp_path)]) == 0
    results, text, runs = _results(tmp_path)
    assert results["cases_run"] == 19
    assert results["failures"] == []
    assert results["metrics"]["precision_at_10"] == 1.0  # the stand-in judge says every result fits
    assert (
        results["metrics"]["notebook_parity"] == 0
    )  # the invented catalog has none of the notebook's titles
    assert [gate["metric"] for gate in results["gates"]] == [gate.metric for gate in run.RETRIEVAL_GATES]
    assert set(results["mood_calibration"]) == {"current", "best"}
    assert len(runs) == 19
    shown = [result for line in runs for result in line["output"]["page"]["results"]]
    assert all(result["title"] not in text and result["synopsis"][:40] not in text for result in shown)


def test_a_dry_advisor_run_scores_the_scripted_answers(tmp_path: Path) -> None:
    argv = ["advisor", "--offline", "--cases", "notebook-epic,notebook-epic-it", "--out", str(tmp_path)]
    assert run.main(argv) == 0
    results, text, runs = _results(tmp_path)
    metrics = results["metrics"]
    assert (metrics["grounding"], metrics["picks"], metrics["language"]) == (1.0, 1.0, 1.0)
    assert metrics["explanations"] == 3.0
    assert metrics["cost_usd_mean"] is None  # the scripted advisor reports no cost
    assert results["advisor"] == {"model": OFFLINE_CHAT_MODEL, "prompt_version": PROMPT_VERSION}
    assert [len(case["cited"]) for case in results["cases"]] == [2, 2]
    assert all(line["output"]["answer"] not in text for line in runs)


@pytest.mark.anyio
async def test_notebook_parity_is_measured_at_the_notebook_slider(search_index: SearchIndex) -> None:
    query = "something cozy with good food and kind friends"
    embedder = HashingEmbedder()
    stand_in = judge.Judge(judge.stand_in_judge())
    default = await Bench(search_index, embedder, stand_in, popularity=0.0).retrieval(Inputs(query=query))
    notebook = await search(
        query, Filters(), NOTEBOOK_POPULARITY, embedder=embedder, search_index=search_index
    )
    assert default.notebook_uids == [result.uid for result in notebook.results]
    assert default.notebook_uids != default.page.uids  # the slider moved the page
    at_notebook = Bench(search_index, embedder, stand_in, popularity=NOTEBOOK_POPULARITY)
    output = await at_notebook.retrieval(Inputs(query=query))
    assert output.notebook_uids == output.page.uids == default.notebook_uids


def test_the_slider_must_stay_in_range() -> None:
    with pytest.raises(SystemExit):
        run.parse_args(["retrieval", "--popularity", "2"])


def test_the_judge_reasons_a_little_and_keeps_room_for_its_verdicts() -> None:
    settings = judge.model_settings()
    assert settings.get("openrouter_reasoning") == {"effort": "low"}
    assert settings.get("max_tokens") == judge.MAX_TOKENS
    assert judge.MAX_TOKENS >= 8000
    assert settings.get("openrouter_provider") == {"data_collection": "deny"}


def test_the_answer_judge_reads_the_catalog_the_advisor_read() -> None:
    moonlit = Title(
        uid=900001, title="Moonlit Duet", synopsis="Two rival pianists share a practice room.",
        genres=("Romance",), year=2004, episodes=12, score=7.5, popularity_rank=101, image_url=None,
        reviews=(Review(score=9, text="The finale made me cry."),),
    )  # fmt: skip
    prompt = judge.answer_prompt("something sad", [moonlit], "[Moonlit Duet](#anime-900001): 12 episodes")
    assert catalog_block([moonlit]) in prompt
    assert 'episodes="12"' in prompt
    assert "The finale made me cry." in prompt
    assert judge.JUDGE_VERSION == "judge-v2"
