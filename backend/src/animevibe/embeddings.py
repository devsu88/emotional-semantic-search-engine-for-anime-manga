"""Embeddings: per-model text templates, the OpenRouter client, a local hashing embedder (spec §3.3).

Documents and queries are embedded differently: each model gets the wrapper its model card asks for.
The template version is recorded in the index manifest, so an index built with other templates is
detected at startup.
"""

import asyncio
import hashlib
import math
import re
import time
from collections import Counter, OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Literal, Protocol

import httpx2
import numpy as np
import numpy.typing as npt
import openai

from animevibe.catalog.models import Title
from animevibe.config import OFFLINE_EMBEDDING_MODEL, DataCollection, Settings, base_model, is_free
from animevibe.errors import UpstreamError, UpstreamRateLimitedError

DOCUMENT_TEMPLATE = "doc-v1"
QUERY_TEMPLATE = "query-v1"
TIMEOUT_S = 10.0
FREE_TIMEOUT_S = 65.0
"""Free endpoints can queue requests, and OpenRouter gives up after 60 s. On 2026-12-12 the free
Nemotron Embed 8B took 40 to 60 s a request, and the 1B less than 1 s."""
FREE_REQUESTS_PER_MINUTE = 20
"""OpenRouter's cap on requests to a free (`:free`) model, whatever the account."""
INTERACTIVE_RETRIES = 2
INGEST_RETRIES = 5
BATCH_SIZE = 64
MAX_IN_FLIGHT = 4
QUERY_CACHE_SIZE = 256
HASHING_DIMENSIONS = 512

InputType = Literal["document", "query"]
Vectors = npt.NDArray[np.float32]
"""One embedding per row, float32: a full ingest would need about 1 GB as Python floats."""


@dataclass(frozen=True, slots=True)
class Document:
    """Text to embed as a document: a title (None for mood prototypes) and a body."""

    title: str | None
    body: str


def document_for(title: Title) -> Document:
    """Template doc-v1: the title, a genres line, then the synopsis."""
    lines = [f"Genres: {', '.join(title.genres)}"] if title.genres else []
    lines.append(title.synopsis)
    return Document(title=title.title, body="\n".join(lines))


def _plain_document(document: Document) -> str:
    return f"{document.title}\n{document.body}" if document.title else document.body


def _plain_query(text: str) -> str:
    return text


def _gemini_document(document: Document) -> str:
    return f"title: {document.title or 'none'} | text: {document.body}"


def _gemini_query(text: str) -> str:
    return f"task: search result | query: {text}"


QWEN_TASK = (
    "Given a description of what someone feels like watching, retrieve anime whose story and mood match it"
)


def _qwen_query(text: str) -> str:
    return f"Instruct: {QWEN_TASK}\nQuery:{text}"


@dataclass(frozen=True, slots=True)
class ModelTemplate:
    wrapper: str
    """Version id of the model-specific wrapper; change it whenever a wrapper changes."""
    document: Callable[[Document], str]
    query: Callable[[str], str]
    input_type: bool = False
    """Send OpenRouter's `input_type` (`document` or `query`): only models that use it."""


NEMOTRON = ModelTemplate("nemotron-v1", _plain_document, _plain_query, input_type=True)

TEMPLATES: dict[str, ModelTemplate] = {
    # Model card: documents "title: {title} | text: {content}", queries "task: search result | query: …".
    "google/gemini-embedding-2": ModelTemplate("gemini-v1", _gemini_document, _gemini_query),
    # Model card: an instruction on queries only.
    "qwen/qwen3-embedding-8b": ModelTemplate("qwen3-v1", _plain_document, _qwen_query),
    # Voyage prepends its own prompts from input_type.
    "mongodb/voyage-4": ModelTemplate("voyage-v1", _plain_document, _plain_query, input_type=True),
    # Trained with "query: " and "passage: " prefixes, which NVIDIA's API adds from input_type
    # (OpenRouter sends `document` as `passage`; with no input_type NVIDIA embeds a query). The
    # text goes plain: a prefix of our own would be doubled.
    "nvidia/nemotron-3.5-embed-8b": NEMOTRON,
    "nvidia/nemotron-3.5-embed-1b": NEMOTRON,
    OFFLINE_EMBEDDING_MODEL: ModelTemplate("plain-v1", _plain_document, _plain_query),
}
"""By model slug without its variant suffix: `…:free` uses the template of `…`."""


def template_for(model: str) -> ModelTemplate:
    try:
        return TEMPLATES[base_model(model)]
    except KeyError:
        known = ", ".join(sorted(TEMPLATES))
        msg = f"no embedding template for {model!r}: add one to TEMPLATES in embeddings.py (known: {known})"
        raise ValueError(msg) from None


def template_version(model: str) -> str:
    return f"{DOCUMENT_TEMPLATE}+{QUERY_TEMPLATE}+{template_for(model).wrapper}"


@dataclass(frozen=True, slots=True)
class EmbedResult:
    vectors: Vectors
    tokens: int = 0
    cost: float | None = None
    """USD as reported by OpenRouter; None when the response did not say."""
    cached: bool = False


class Embedder(Protocol):
    @property
    def model(self) -> str: ...

    async def embed_documents(
        self, documents: Sequence[Document], progress: Callable[[int, int], None] | None = None
    ) -> EmbedResult: ...

    async def embed_query(self, text: str) -> EmbedResult: ...

    async def aclose(self) -> None: ...


class _LRU:
    def __init__(self, size: int) -> None:
        self.size = size
        self._items: OrderedDict[str, EmbedResult] = OrderedDict()

    def get(self, key: str) -> EmbedResult | None:
        found = self._items.get(key)
        if found is not None:
            self._items.move_to_end(key)
        return found

    def put(self, key: str, value: EmbedResult) -> None:
        self._items[key] = value
        self._items.move_to_end(key)
        while len(self._items) > self.size:
            self._items.popitem(last=False)

    def __len__(self) -> int:
        return len(self._items)


class _BaseEmbedder:
    def __init__(self, model: str, *, query_cache: bool = True) -> None:
        self._model = model
        self.template = template_for(model)
        self.template_version = template_version(model)
        self.query_cache = _LRU(QUERY_CACHE_SIZE if query_cache else 0)

    @property
    def model(self) -> str:
        return self._model

    async def _embed(self, texts: list[str], input_type: InputType) -> EmbedResult:
        raise NotImplementedError

    async def embed_documents(
        self, documents: Sequence[Document], progress: Callable[[int, int], None] | None = None
    ) -> EmbedResult:
        """Embed in batches of BATCH_SIZE, MAX_IN_FLIGHT at a time. The first failing batch fails all."""
        texts = [self.template.document(document) for document in documents]
        batches = [texts[start : start + BATCH_SIZE] for start in range(0, len(texts), BATCH_SIZE)]
        limit = asyncio.Semaphore(MAX_IN_FLIGHT)
        done = 0

        async def run(batch: list[str]) -> EmbedResult:
            nonlocal done
            async with limit:
                result = await self._embed(batch, "document")
            done += len(batch)
            if progress is not None:
                progress(done, len(texts))
            return result

        try:
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(run(batch)) for batch in batches]
        except ExceptionGroup as failed:
            raise failed.exceptions[0] from None
        results = [task.result() for task in tasks]
        if not results:
            return EmbedResult(vectors=np.empty((0, 0), dtype=np.float32))
        if len({result.vectors.shape[1] for result in results}) != 1:
            raise UpstreamError from ValueError("batches returned vectors of different sizes")
        costs = [result.cost for result in results if result.cost is not None]
        return EmbedResult(
            vectors=np.concatenate([result.vectors for result in results]),
            tokens=sum(result.tokens for result in results),
            cost=math.fsum(costs) if costs else None,
        )

    async def embed_query(self, text: str) -> EmbedResult:
        """Embed a query with the query template; repeated queries come from an LRU cache."""
        key = f"{self.model}\x00{self.template_version}\x00{text}"
        hit = self.query_cache.get(key)
        if hit is not None:
            return replace(hit, tokens=0, cost=0.0, cached=True)
        result = await self._embed([self.template.query(text)], "query")
        self.query_cache.put(key, result)
        return result

    async def aclose(self) -> None:
        """Release network resources; nothing to release by default."""


class Pacer:
    """Starts calls at least `interval` seconds apart, in arrival order."""

    def __init__(self, interval: float) -> None:
        self.interval = interval
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            self._next = start + self.interval
        if start > now:
            await asyncio.sleep(start - now)

    async def settle(self) -> None:
        """Wait until a call could start at once, without taking its turn."""
        async with self._lock:
            delay = self._next - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)


class OpenRouterEmbedder(_BaseEmbedder):
    """OpenRouter's OpenAI-compatible embeddings endpoint, through the openai client.

    The client retries 429, 5xx, timeouts and connection errors with exponential backoff and jitter,
    honouring Retry-After; `max_retries` is INTERACTIVE_RETRIES for the API and INGEST_RETRIES for
    the ingest. A free model gets FREE_TIMEOUT_S, and its requests start no faster than
    FREE_REQUESTS_PER_MINUTE.
    """

    def __init__(
        self,
        model: str,
        *,
        api_key: str,
        base_url: str,
        max_retries: int,
        data_collection: DataCollection = "deny",
        http_client: httpx2.AsyncClient | None = None,
        query_cache: bool = True,
    ) -> None:
        super().__init__(model, query_cache=query_cache)
        self.data_collection = data_collection
        self.pacer = Pacer(60.0 / FREE_REQUESTS_PER_MINUTE) if is_free(model) else None
        self._client = openai.AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            max_retries=max_retries,
            timeout=FREE_TIMEOUT_S if is_free(model) else TIMEOUT_S,
            http_client=http_client,
        )

    async def aclose(self) -> None:
        await self._client.close()

    async def _embed(self, texts: list[str], input_type: InputType) -> EmbedResult:
        extra: dict[str, object] = {"provider": {"data_collection": self.data_collection}}
        if self.template.input_type:
            extra["input_type"] = input_type
        if self.pacer is not None:
            await self.pacer.wait()
        try:
            response = await self._client.embeddings.create(
                model=self.model, input=texts, encoding_format="float", extra_body=extra
            )
        except openai.RateLimitError as exc:
            raise UpstreamRateLimitedError(exc.response.headers.get("retry-after")) from exc
        except openai.APIError as exc:  # other statuses, timeouts, connection errors, bad bodies
            raise UpstreamError from exc

        data = sorted(response.data or [], key=lambda item: item.index)
        sizes = {len(item.embedding) for item in data}
        if len(data) != len(texts) or len(sizes) != 1 or 0 in sizes:
            msg = f"{len(data)} vectors of sizes {sorted(sizes)} for {len(texts)} inputs"
            raise UpstreamError from ValueError(msg)
        vectors = np.asarray([item.embedding for item in data], dtype=np.float32)
        if not np.isfinite(vectors).all():
            raise UpstreamError from ValueError("embeddings response holds non-finite values")
        usage = response.usage
        cost = (usage.model_extra or {}).get("cost") if usage is not None else None
        return EmbedResult(
            vectors=vectors,
            tokens=usage.prompt_tokens if usage is not None else 0,
            cost=float(cost) if isinstance(cost, int | float) else None,
        )


_TOKEN = re.compile(r"[^\W\d_]{3,}")
_STOPWORD_TEXT = """
    about above after again against all also and any anime are around because been before being between
    both but can cannot could did does doing down during each even every few for from further genres
    get gets give gives had has have having her here hers him his how into its just like little looking
    make makes maybe more most much must need nor not now off once only other our out over own really
    recommend same series she should show shows some something story such than that the their them then
    there these they thing things think this those through too truly under until very want wants was
    way were what when where which while who whom why will with would you your
"""
_STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def hash_vector(text: str) -> list[float]:
    """Signed feature hashing of the words of `text` into HASHING_DIMENSIONS, normalized to length 1."""
    counts = Counter(word for word in _TOKEN.findall(text.lower()) if word not in _STOPWORDS)
    vector = [0.0] * HASHING_DIMENSIONS
    for word, count in counts.items():
        digest = int.from_bytes(hashlib.blake2b(word.encode(), digest_size=8).digest(), "big")
        sign = 1.0 if digest >> 63 else -1.0
        vector[digest % HASHING_DIMENSIONS] += sign * (1.0 + math.log(count))
    norm = math.sqrt(math.fsum(value * value for value in vector))
    if norm == 0.0:
        vector[0] = 1.0
        return vector
    return [value / norm for value in vector]


class HashingEmbedder(_BaseEmbedder):
    """Deterministic and local: shared words make texts similar. For tests and offline mode only."""

    def __init__(self, *, query_cache: bool = True) -> None:
        super().__init__(OFFLINE_EMBEDDING_MODEL, query_cache=query_cache)

    async def _embed(self, texts: list[str], input_type: InputType) -> EmbedResult:
        tokens = sum(len(_TOKEN.findall(text)) for text in texts)
        vectors = np.asarray([hash_vector(text) for text in texts], dtype=np.float32)
        return EmbedResult(vectors=vectors, tokens=tokens, cost=0.0)


def make_embedder(settings: Settings, *, max_retries: int) -> Embedder:
    """The embedder for the active model: OpenRouter online, the hashing embedder offline."""
    if settings.offline:
        return HashingEmbedder(query_cache=settings.query_cache)
    return OpenRouterEmbedder(
        settings.embedding_model,
        api_key=settings.api_key(),
        base_url=settings.openrouter_base_url,
        max_retries=max_retries,
        data_collection=settings.data_collection_for(settings.embedding_model),
        query_cache=settings.query_cache,
    )
