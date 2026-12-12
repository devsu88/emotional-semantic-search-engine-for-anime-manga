"""API tests: routes, errors, headers and logs, through FastAPI's in-process test client."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from animevibe.api import create_app
from animevibe.api.middleware import CONTENT_SECURITY_POLICY
from animevibe.config import OFFLINE_EMBEDDING_MODEL, Settings
from animevibe.embeddings import Embedder, EmbedResult, HashingEmbedder, OpenRouterEmbedder

QUERY = "a quiet story about a lighthouse keeper and the letters she never sends"
KEY = "test-key-for-the-api-suite"
FAST_RETRY = {"retry-after-ms": "1"}
RESULT_FIELDS = {
    "uid", "rank", "title", "year", "episodes", "score", "popularity_rank", "genres", "synopsis",
    "image_url", "url", "similarity", "combined",
}  # fmt: skip


class RefusingEmbedder(HashingEmbedder):
    async def embed_query(self, text: str) -> EmbedResult:
        raise AssertionError("the embedder must not be called")


class BrokenEmbedder(HashingEmbedder):
    async def embed_query(self, text: str) -> EmbedResult:
        msg = f"boom while embedding {text}"
        raise RuntimeError(msg)


def fake_openrouter(*responses: httpx2.Response) -> OpenRouterEmbedder:
    """An OpenRouter embedder for the offline model, answering only the queued responses."""
    queued = list(responses)

    async def handler(_: httpx2.Request) -> httpx2.Response:
        return queued.pop(0) if len(queued) > 1 else queued[0]

    return OpenRouterEmbedder(
        OFFLINE_EMBEDDING_MODEL,
        api_key=KEY,
        base_url="https://openrouter.test/api/v1",
        max_retries=2,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )


def start(settings: Settings, embedder: Embedder | None = None) -> TestClient:
    return TestClient(create_app(settings, embedder=embedder), raise_server_exceptions=False)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with start(settings) as test_client:
        yield test_client


@pytest.fixture
def online_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        offline=False,
        openrouter_api_key=KEY,
        data_dir=tmp_path / "data",
        static_dir=tmp_path / "no-dist",
    )


def detail(response: httpx2.Response | Any) -> dict[str, str]:
    body = response.json()
    assert set(body) == {"detail"}
    assert set(body["detail"]) == {"code", "message"}
    return body["detail"]


def assert_security_headers(response: Any) -> None:
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert len(response.headers["x-request-id"]) == 32


# --- meta ---------------------------------------------------------------------------------------


def test_meta_offline_describes_the_fixture_index(client: TestClient) -> None:
    response = client.get("/api/meta")
    assert response.status_code == 200
    meta = response.json()
    assert meta["titles"] == 24
    assert meta["snapshot"] == "Invented catalog (offline mode)"
    assert meta["genres"][0] == {"name": "Drama", "count": meta["genres"][0]["count"]}
    counts = [genre["count"] for genre in meta["genres"]]
    assert counts == sorted(counts, reverse=True)
    assert meta["years"] == {"min": 1988, "max": 2021}
    assert meta["moods"] == ["neutral", "melancholic", "epic", "romantic", "dark", "lighthearted", "cozy"]
    assert meta["limits"] == {"query": [3, 500], "followups": 8, "message": 1000}
    assert meta["models"] == {"chat": "offline/scripted", "embedding": "offline/feature-hashing"}
    assert meta["index"]["status"] == "ready"
    assert meta["index"]["partial"] is False
    assert meta["index"]["built_at"].endswith("Z") or "+00:00" in meta["index"]["built_at"]


def test_meta_without_an_index(online_settings: Settings) -> None:
    with start(online_settings, RefusingEmbedder()) as client:
        meta = client.get("/api/meta").json()
    assert meta["index"] == {"status": "missing", "built_at": None, "partial": False}
    assert (meta["titles"], meta["genres"], meta["years"], meta["snapshot"]) == (0, [], None, None)
    assert meta["models"] == {"chat": "openai/gpt-6-luna", "embedding": "nvidia/nemotron-3.5-embed-1b:free"}


# --- search -------------------------------------------------------------------------------------


def test_search_returns_ten_results_with_mood_and_timings(client: TestClient) -> None:
    response = client.post("/api/search", json={"query": "  something cozy with good food and kind friends "})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"mood", "popularity", "results", "timings_ms"}
    assert body["mood"] == "cozy"
    assert body["popularity"] == 0.0  # popularity ignored unless asked for (spec C-8)
    assert len(body["results"]) == 10
    assert all(set(result) == RESULT_FIELDS for result in body["results"])
    assert [result["rank"] for result in body["results"]] == list(range(1, 11))
    assert set(body["timings_ms"]) == {"embed", "query", "rank", "total"}
    assert "review" not in response.text.lower()


def test_search_applies_filters_and_the_slider(client: TestClient) -> None:
    body = client.post(
        "/api/search",
        json={
            "query": "love and longing",
            "filters": {"genres": ["Romance", "Romance"], "year_from": 2000, "min_score": 7.5},
            "popularity": -1,
        },
    ).json()
    assert body["popularity"] == -1
    assert body["results"]
    for result in body["results"]:
        assert "Romance" in result["genres"]
        assert result["year"] >= 2000
        assert result["score"] >= 7.5


@pytest.mark.parametrize(
    ("payload", "where"),
    [
        ({"query": "  a  "}, "query"),
        ({"query": "x" * 501}, "query"),
        ({}, "query"),
        ({"query": 5}, "query"),
        ({"query": QUERY, "mood": "dark"}, "mood"),
        ({"query": QUERY, "filters": {"genre": "Drama"}}, "filters.genre"),
        ({"query": QUERY, "popularity": 1.5}, "popularity"),
        ({"query": QUERY, "filters": {"min_score": 11}}, "filters.min_score"),
        ({"query": QUERY, "filters": {"year_from": 1850}}, "filters.year_from"),
        ({"query": QUERY, "filters": {"year_from": 2010, "year_to": 2000}}, "year_from must not be after"),
        ({"query": QUERY, "filters": {"genres": ["Cooking Battles"]}}, "filters.genres"),
    ],
)
def test_invalid_searches_are_rejected_without_echoing_the_input(
    client: TestClient, payload: dict[str, Any], where: str
) -> None:
    response = client.post("/api/search", json=payload)
    assert response.status_code == 422
    error = detail(response)
    assert error["code"] == "validation"
    assert where in error["message"]
    assert QUERY not in response.text
    assert "x" * 50 not in response.text
    assert_security_headers(response)


def test_malformed_json_is_a_validation_error(client: TestClient) -> None:
    response = client.post("/api/search", content=b'{"query": ', headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert detail(response) == {"code": "validation", "message": "The body is not valid JSON"}


@pytest.mark.parametrize("chunked", [False, True])
def test_a_body_over_64_kb_is_rejected(client: TestClient, chunked: bool) -> None:
    body = json.dumps({"query": "y" * 70_000}).encode()
    content = iter([body[:40_000], body[40_000:]]) if chunked else body
    response = client.post("/api/search", content=content, headers={"content-type": "application/json"})
    assert response.status_code == 422
    assert detail(response) == {"code": "validation", "message": "The request body is over 64 KB."}


def test_a_missing_index_answers_503_without_calling_the_provider(online_settings: Settings) -> None:
    with start(online_settings, RefusingEmbedder()) as client:
        response = client.post("/api/search", json={"query": QUERY})
    assert response.status_code == 503
    error = detail(response)
    assert error["code"] == "index_missing"
    assert "make ingest" in error["message"]


def test_an_index_from_another_model_answers_503(online_settings: Settings, built_index: Path) -> None:
    online_settings.data_dir.mkdir(parents=True)
    (online_settings.data_dir / "index").symlink_to(built_index)
    with start(online_settings, RefusingEmbedder()) as client:
        assert client.get("/api/meta").json()["index"]["status"] == "model_mismatch"
        response = client.post("/api/search", json={"query": QUERY})
    assert response.status_code == 503
    assert detail(response)["code"] == "index_model_mismatch"


def test_a_provider_that_stays_rate_limited_answers_503_with_retry_after(settings: Settings) -> None:
    limited = httpx2.Response(
        429, headers={**FAST_RETRY, "retry-after": "7"}, json={"error": {"message": "x"}}
    )
    with start(settings, fake_openrouter(limited)) as client:
        response = client.post("/api/search", json={"query": QUERY})
    assert response.status_code == 503
    assert detail(response)["code"] == "upstream_rate_limited"
    assert response.headers["retry-after"] == "7"
    assert_security_headers(response)


def test_a_failing_provider_answers_502_without_its_details(settings: Settings) -> None:
    failing = httpx2.Response(500, headers=FAST_RETRY, json={"error": {"message": "provider internals"}})
    with start(settings, fake_openrouter(failing)) as client:
        response = client.post("/api/search", json={"query": QUERY})
    assert response.status_code == 502
    assert detail(response)["code"] == "upstream_error"
    assert "internals" not in response.text


def test_an_unexpected_error_answers_500_with_headers_and_is_logged(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    with start(settings, BrokenEmbedder()) as client:
        response = client.post("/api/search", json={"query": QUERY})
    assert response.status_code == 500
    assert detail(response) == {"code": "internal", "message": "Something went wrong on the server."}
    assert "boom" not in response.text
    assert_security_headers(response)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    errors = [line for line in lines if line["event"] == "unhandled_error"]
    assert len(errors) == 1
    assert errors[0]["request_id"] == response.headers["x-request-id"]
    assert "exception" in errors[0]


# --- routing, headers, static files -------------------------------------------------------------


def test_unknown_routes_and_methods_use_the_error_shape(client: TestClient) -> None:
    missing = client.get("/api/nothing-here")
    assert missing.status_code == 404
    assert detail(missing)["code"] == "not_found"
    wrong_method = client.get("/api/search")
    assert wrong_method.status_code == 405
    assert detail(wrong_method)["code"] == "method_not_allowed"
    assert wrong_method.headers["allow"] == "POST"
    assert_security_headers(missing)
    assert_security_headers(wrong_method)


def test_a_built_frontend_leaves_the_api_errors_alone(settings: Settings, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Vibe</title>", encoding="utf-8")
    with start(settings.model_copy(update={"static_dir": dist})) as client:
        wrong_method = client.get("/api/search")
        put = client.put("/api/chat")
        missing = client.get("/api/nothing-here")
        page = client.get("/")
    assert (wrong_method.status_code, wrong_method.headers["allow"]) == (405, "POST")
    assert detail(wrong_method)["code"] == "method_not_allowed"
    assert (put.status_code, put.headers["allow"]) == (405, "POST")
    assert missing.status_code == 404
    assert detail(missing)["code"] == "not_found"
    assert page.status_code == 200


def test_static_files_carry_the_security_headers(settings: Settings, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Vibe</title>", encoding="utf-8")
    with start(settings.model_copy(update={"static_dir": dist})) as client:
        page = client.get("/")
        missing = client.get("/assets/missing.js")
    assert page.status_code == 200
    assert "<title>Vibe</title>" in page.text
    assert_security_headers(page)
    assert missing.status_code == 404
    assert_security_headers(missing)


def test_every_response_gets_its_own_request_id(client: TestClient) -> None:
    ids = {client.get("/api/meta").headers["x-request-id"] for _ in range(3)}
    assert len(ids) == 3


def test_api_types_name_the_operations(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()
    assert schema["paths"]["/api/search"]["post"]["operationId"] == "search_titles"
    assert schema["paths"]["/api/meta"]["get"]["operationId"] == "get_meta"
    assert "HTTPValidationError" not in schema["components"]["schemas"]


# --- logs and secrets ---------------------------------------------------------------------------


def test_one_json_log_line_per_request_without_query_or_key(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    keyed = settings.model_copy(update={"openrouter_api_key": KEY})
    with start(keyed) as client:
        ok = client.post("/api/search", json={"query": QUERY, "filters": {"genres": ["Drama"]}})
        bad = client.post("/api/search", json={"query": QUERY, "popularity": 3})
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert QUERY not in output
    assert KEY not in output
    requests = [
        line for line in map(json.loads, (raw for raw in captured.out.splitlines() if raw.startswith("{")))
        if line["event"] == "request"
    ]  # fmt: skip
    assert [line["request_id"] for line in requests] == [
        ok.headers["x-request-id"],
        bad.headers["x-request-id"],
    ]
    first, second = requests
    found = ok.json()
    assert (first["route"], first["status"]) == ("/api/search", 200)
    assert (first["mood"], first["results"]) == (found["mood"], len(found["results"]))
    assert first["filters"]["genres"] == ["Drama"]
    assert set(first["timings_ms"]) == {"embed", "query", "rank", "total"}
    assert first["embedding_model"] == OFFLINE_EMBEDDING_MODEL
    assert (second["status"], second["error"]) == (422, "validation")


def test_app_refuses_to_start_online_without_a_key() -> None:
    with pytest.raises(ValidationError, match="OPENROUTER_API_KEY is not set"):
        Settings(_env_file=None, offline=False)


def test_an_embedding_model_without_a_template_stops_the_startup(online_settings: Settings) -> None:
    unknown = online_settings.model_copy(update={"embedding_model": "acme/unknown-embedder"})
    with pytest.raises(ValueError, match="TEMPLATES"), start(unknown):
        pass
