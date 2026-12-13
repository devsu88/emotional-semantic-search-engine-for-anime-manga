"""Embeddings: request bodies per model, batching, retries, error mapping and the query cache.

OpenRouter is replaced by an in-process transport: no request leaves the test.
"""

import asyncio
import dataclasses
import itertools
import json
import math
import time
from typing import Any

import httpx2
import numpy as np
import pytest

from animevibe import embeddings
from animevibe.catalog.models import Title
from animevibe.config import DataCollection, Settings
from animevibe.embeddings import Document, EmbedResult, HashingEmbedder, OpenRouterEmbedder
from animevibe.errors import UpstreamError, UpstreamRateLimitedError

pytestmark = pytest.mark.anyio

FAST_RETRY = {"retry-after-ms": "1"}


def embedding_body(inputs: list[str], *, cost: float | None = 0.0001, size: int = 4) -> dict[str, Any]:
    data = [
        {"object": "embedding", "index": i, "embedding": [float(i), float(len(text)), 0.0, 1.0][:size]}
        for i, text in enumerate(inputs)
    ]
    usage: dict[str, Any] = {"prompt_tokens": 3 * len(inputs), "total_tokens": 3 * len(inputs)}
    if cost is not None:
        usage["cost"] = cost
    return {"object": "list", "model": "m", "data": list(reversed(data)), "usage": usage}


class FakeOpenRouter:
    """Answers queued responses (or raises queued errors), then valid embeddings."""

    def __init__(self, *queued: httpx2.Response | Exception, delay: float = 0.0) -> None:
        self.queued = list(queued)
        self.delay = delay
        self.bodies: list[dict[str, Any]] = []
        self.authorization: list[str | None] = []
        self.in_flight = 0
        self.max_in_flight = 0

    async def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.bodies.append(body)
        self.authorization.append(request.headers.get("authorization"))
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(self.delay)
            if self.queued:
                item = self.queued.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item
            return httpx2.Response(200, json=embedding_body(body["input"]))
        finally:
            self.in_flight -= 1


def embedder_for(
    fake: FakeOpenRouter,
    model: str = "google/gemini-embedding-2",
    retries: int = 2,
    data_collection: DataCollection = "deny",
) -> OpenRouterEmbedder:
    return OpenRouterEmbedder(
        model,
        api_key="test-key",
        base_url="https://openrouter.test/api/v1",
        max_retries=retries,
        data_collection=data_collection,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(fake)),
    )


def docs(count: int) -> list[Document]:
    return [Document(title=f"Title {i}", body=f"Genres: Drama\nSynopsis number {i}.") for i in range(count)]


async def test_gemini_request_body() -> None:
    fake = FakeOpenRouter()
    embedder = embedder_for(fake)
    await embedder.embed_documents([Document("Moonlit Duet", "Genres: Romance\nA tender romance.")])
    await embedder.embed_query("something sad")
    document, query = fake.bodies
    assert document["input"] == ["title: Moonlit Duet | text: Genres: Romance\nA tender romance."]
    assert query["input"] == ["task: search result | query: something sad"]
    for body in fake.bodies:
        assert body["model"] == "google/gemini-embedding-2"
        assert body["encoding_format"] == "float"
        assert body["provider"] == {"data_collection": "deny"}
        assert "input_type" not in body


async def test_gemini_document_without_title() -> None:
    fake = FakeOpenRouter()
    await embedder_for(fake).embed_documents([Document(None, "a quiet, wistful story")])
    assert fake.bodies[0]["input"] == ["title: none | text: a quiet, wistful story"]


async def test_qwen_instructs_queries_only() -> None:
    fake = FakeOpenRouter()
    embedder = embedder_for(fake, "qwen/qwen3-embedding-8b")
    await embedder.embed_documents([Document("Moonlit Duet", "A tender romance.")])
    await embedder.embed_query("something sad")
    assert fake.bodies[0]["input"] == ["Moonlit Duet\nA tender romance."]
    assert fake.bodies[1]["input"] == [f"Instruct: {embeddings.QWEN_TASK}\nQuery:something sad"]
    assert all("input_type" not in body for body in fake.bodies)


async def test_voyage_sends_input_type() -> None:
    fake = FakeOpenRouter()
    embedder = embedder_for(fake, "mongodb/voyage-4")
    await embedder.embed_documents([Document("Moonlit Duet", "A tender romance.")])
    await embedder.embed_query("something sad")
    assert [(body["input_type"], body["input"]) for body in fake.bodies] == [
        ("document", ["Moonlit Duet\nA tender romance."]),
        ("query", ["something sad"]),
    ]


async def test_nemotron_sends_plain_text_with_input_type() -> None:
    fake = FakeOpenRouter()
    embedder = embedder_for(fake, "nvidia/nemotron-3.5-embed-1b:free", data_collection="allow")
    await embedder.embed_documents([Document("Moonlit Duet", "A tender romance.")])
    await embedder.embed_query("something sad")
    assert [(body["input_type"], body["input"]) for body in fake.bodies] == [
        ("document", ["Moonlit Duet\nA tender romance."]),
        ("query", ["something sad"]),
    ]
    assert all(body["provider"] == {"data_collection": "allow"} for body in fake.bodies)
    assert all(body["model"] == "nvidia/nemotron-3.5-embed-1b:free" for body in fake.bodies)


@pytest.mark.parametrize("paid", ["nvidia/nemotron-3.5-embed-1b", "nvidia/nemotron-3.5-embed-8b"])
def test_a_free_variant_uses_the_template_of_its_model(paid: str) -> None:
    free = f"{paid}:free"
    assert embeddings.template_for(free) is embeddings.template_for(paid) is embeddings.NEMOTRON
    assert embeddings.template_version(free) == "doc-v1+query-v1+nemotron-v1"


def test_free_models_get_the_longer_timeout_and_a_pacer() -> None:
    free = embedder_for(FakeOpenRouter(), "nvidia/nemotron-3.5-embed-8b:free")
    paid = embedder_for(FakeOpenRouter())
    assert (free._client.timeout, paid._client.timeout) == (embeddings.FREE_TIMEOUT_S, embeddings.TIMEOUT_S)
    assert free.pacer is not None
    assert free.pacer.interval == 60.0 / embeddings.FREE_REQUESTS_PER_MINUTE
    assert paid.pacer is None


async def test_a_free_model_spaces_its_requests() -> None:
    fake = FakeOpenRouter()
    embedder = embedder_for(fake, "nvidia/nemotron-3.5-embed-8b:free")
    assert embedder.pacer is not None
    embedder.pacer.interval = 0.05
    started = asyncio.get_running_loop().time()
    await embedder.embed_documents(docs(3 * embeddings.BATCH_SIZE))
    assert len(fake.bodies) == 3
    assert asyncio.get_running_loop().time() - started >= 0.1


async def test_the_pacer_keeps_arrival_order_and_spacing() -> None:
    pacer = embeddings.Pacer(0.02)
    starts: list[tuple[int, float]] = []

    async def call(number: int) -> None:
        await pacer.wait()
        starts.append((number, asyncio.get_running_loop().time()))

    async with asyncio.TaskGroup() as group:
        for number in range(4):
            group.create_task(call(number))
    assert [number for number, _ in starts] == [0, 1, 2, 3]
    gaps = [later - earlier for (_, earlier), (_, later) in itertools.pairwise(starts)]
    assert all(gap >= 0.015 for gap in gaps)


async def test_key_travels_only_in_the_authorization_header() -> None:
    fake = FakeOpenRouter()
    await embedder_for(fake).embed_query("q")
    assert fake.authorization == ["Bearer test-key"]
    assert "test-key" not in json.dumps(fake.bodies)


def test_document_template() -> None:
    title = Title(
        uid=1,
        title="T",
        synopsis="S.",
        genres=("Drama", "Romance"),
        year=None,
        episodes=None,
        score=None,
        popularity_rank=5,
        image_url=None,
    )
    assert embeddings.document_for(title) == Document("T", "Genres: Drama, Romance\nS.")
    assert embeddings.document_for(dataclasses.replace(title, genres=())) == Document("T", "S.")


async def test_documents_go_in_batches_in_order() -> None:
    fake = FakeOpenRouter()
    seen: list[tuple[int, int]] = []
    result = await embedder_for(fake).embed_documents(
        docs(130), progress=lambda done, total: seen.append((done, total))
    )
    assert [len(body["input"]) for body in fake.bodies] == [64, 64, 2]
    assert result.vectors.shape == (130, 4)
    assert result.vectors.dtype == np.float32
    # Each fake vector starts with the input's index in its batch: order survives the reordered response.
    assert result.vectors[:, 0].tolist() == [float(i % 64) for i in range(130)]
    assert result.tokens == 3 * 130
    assert result.cost == pytest.approx(3 * 0.0001)
    assert seen[-1] == (130, 130)


async def test_at_most_four_batches_in_flight() -> None:
    fake = FakeOpenRouter(delay=0.01)
    await embedder_for(fake).embed_documents(docs(64 * 10))
    assert len(fake.bodies) == 10
    assert fake.max_in_flight == embeddings.MAX_IN_FLIGHT


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_transient_errors_are_retried(status: int) -> None:
    fake = FakeOpenRouter(httpx2.Response(status, headers=FAST_RETRY, json={"error": {"message": "busy"}}))
    result = await embedder_for(fake).embed_query("q")
    assert len(fake.bodies) == 2
    assert result.vectors.shape == (1, 4)


async def test_rate_limit_after_retries_passes_retry_after_on() -> None:
    limited = httpx2.Response(
        429, headers={**FAST_RETRY, "retry-after": "7"}, json={"error": {"message": "slow"}}
    )
    fake = FakeOpenRouter(limited, limited, limited)
    with pytest.raises(UpstreamRateLimitedError) as caught:
        await embedder_for(fake, retries=2).embed_query("q")
    assert len(fake.bodies) == 3
    assert caught.value.retry_after == "7"
    assert caught.value.headers == {"Retry-After": "7"}


async def test_server_errors_after_retries_become_upstream_error() -> None:
    failing = httpx2.Response(
        502, headers=FAST_RETRY, json={"error": {"message": "provider exploded: secret detail"}}
    )
    fake = FakeOpenRouter(failing, failing, failing)
    with pytest.raises(UpstreamError) as caught:
        await embedder_for(fake, retries=2).embed_query("q")
    assert len(fake.bodies) == 3
    assert "secret detail" not in caught.value.message


async def test_client_errors_are_not_retried() -> None:
    fake = FakeOpenRouter(httpx2.Response(400, json={"error": {"message": "bad model"}}))
    with pytest.raises(UpstreamError):
        await embedder_for(fake).embed_query("q")
    assert len(fake.bodies) == 1


async def test_timeouts_become_upstream_error() -> None:
    fake = FakeOpenRouter(httpx2.ReadTimeout("slow provider"))
    embedder = embedder_for(fake, retries=0)
    with pytest.raises(UpstreamError):
        await embedder.embed_query("q")
    assert embedder._client.timeout == embeddings.TIMEOUT_S == 10.0


@pytest.mark.parametrize(
    "body",
    [
        {"object": "list", "data": [], "usage": {"prompt_tokens": 1, "total_tokens": 1}},
        {
            "object": "list",
            "data": [{"index": 0, "embedding": [1.0, float("nan")]}, {"index": 1, "embedding": [1.0, 2.0]}],
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
        {
            "object": "list",
            "data": [{"index": 0, "embedding": [1.0, 2.0]}, {"index": 1, "embedding": [1.0]}],
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
    ],
)
async def test_malformed_responses_are_rejected(body: dict[str, Any]) -> None:
    content = json.dumps(body).encode()  # allows NaN, as a broken provider might send
    fake = FakeOpenRouter(httpx2.Response(200, content=content, headers={"content-type": "application/json"}))
    with pytest.raises(UpstreamError):
        await embedder_for(fake).embed_documents(docs(2))


async def test_one_failing_batch_fails_the_whole_call() -> None:
    fake = FakeOpenRouter(
        httpx2.Response(200, json=embedding_body(["x"] * 64)), httpx2.Response(400, json={})
    )
    with pytest.raises(UpstreamError):
        await embedder_for(fake).embed_documents(docs(64 * 3))


async def test_missing_cost_is_unknown_not_zero() -> None:
    fake = FakeOpenRouter(httpx2.Response(200, json=embedding_body(["q"], cost=None)))
    assert (await embedder_for(fake).embed_query("q")).cost is None


async def test_repeated_queries_come_from_the_cache() -> None:
    fake = FakeOpenRouter()
    embedder = embedder_for(fake)
    first = await embedder.embed_query("a cozy show")
    again = await embedder.embed_query("a cozy show")
    other = await embedder.embed_query("a dark show")
    assert len(fake.bodies) == 2
    assert np.array_equal(again.vectors, first.vectors)
    assert (again.cached, again.tokens, again.cost) == (True, 0, 0.0)
    assert not other.cached
    assert embedder.query_cache.size == embeddings.QUERY_CACHE_SIZE


async def test_without_the_cache_every_query_asks_the_model() -> None:
    fake = FakeOpenRouter()
    embedder = OpenRouterEmbedder(
        "google/gemini-embedding-2",
        api_key="test-key",
        base_url="https://openrouter.test/api/v1",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(fake)),
        query_cache=False,
    )
    first = await embedder.embed_query("a cozy show")
    again = await embedder.embed_query("a cozy show")
    assert len(fake.bodies) == 2
    assert not first.cached
    assert not again.cached
    assert len(embedder.query_cache) == 0


def test_lru_evicts_the_least_recently_used() -> None:
    cache = embeddings._LRU(2)
    one = np.ones((1, 1), dtype=np.float32)
    cache.put("a", EmbedResult(one))
    cache.put("b", EmbedResult(one))
    assert cache.get("a") is not None
    cache.put("c", EmbedResult(one))
    assert cache.get("b") is None
    assert cache.get("a") is not None
    assert len(cache) == 2


def cosine(a: list[float], b: list[float]) -> float:
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


def test_hashing_vectors_are_deterministic_unit_vectors() -> None:
    vector = embeddings.hash_vector("A quiet, melancholic story about rain")
    assert vector == embeddings.hash_vector("A quiet, melancholic story about rain")
    assert len(vector) == embeddings.HASHING_DIMENSIONS
    assert math.isclose(math.fsum(value * value for value in vector), 1.0)
    assert embeddings.hash_vector("!!! ???")[0] == 1.0


def test_hashing_similarity_follows_shared_words() -> None:
    query = embeddings.hash_vector("something melancholic and quiet with rain")
    close = embeddings.hash_vector("A melancholic, quiet season of rain in a fishing town.")
    far = embeddings.hash_vector("A goofy, colorful romp for kids with slapstick chases.")
    assert cosine(query, close) > 0.5 > 0.1 > cosine(query, far)


async def test_hashing_embedder_costs_nothing() -> None:
    result = await HashingEmbedder().embed_documents(docs(3))
    assert (result.vectors.shape, result.cost) == ((3, 512), 0.0)


def test_unknown_models_need_a_template() -> None:
    with pytest.raises(ValueError, match="add one to TEMPLATES"):
        embeddings.template_for("acme/embed-1")
    assert embeddings.template_version("google/gemini-embedding-2") == "doc-v1+query-v1+gemini-v1"


def test_make_embedder_picks_by_mode() -> None:
    offline = embeddings.make_embedder(Settings(_env_file=None, offline=True), max_retries=2)
    assert isinstance(offline, HashingEmbedder)
    online = embeddings.make_embedder(
        Settings(_env_file=None, openrouter_api_key="test-key", embedding_model="qwen/qwen3-embedding-8b"),
        max_retries=embeddings.INGEST_RETRIES,
    )
    assert isinstance(online, OpenRouterEmbedder)
    assert online.model == "qwen/qwen3-embedding-8b"
    assert online._client.max_retries == 5
    assert online.data_collection == "deny"


def test_the_default_free_embedder_allows_data_collection() -> None:
    online = embeddings.make_embedder(Settings(_env_file=None, openrouter_api_key="test-key"), max_retries=2)
    assert isinstance(online, OpenRouterEmbedder)
    assert online.model == "nvidia/nemotron-3.5-embed-1b:free"
    assert online.data_collection == "allow"


async def test_settle_waits_out_the_turn_without_taking_the_next_one() -> None:
    pacer = embeddings.Pacer(0.05)
    await pacer.wait()
    started = time.monotonic()
    await pacer.settle()
    settled = time.monotonic()
    await pacer.wait()
    assert settled - started >= 0.04
    assert time.monotonic() - settled < 0.03
