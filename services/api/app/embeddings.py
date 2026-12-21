"""Embeddings for AI search: text in, vectors out. Phase 1 of docs/ai-search/.

An embedding is a list of numbers that stands for a text's meaning: texts
that mean similar things get vectors that point the same way. Search compares
a query's vector with each title's (Phase 4).

EmbeddingProvider is all the rest of the API knows about. OpenAIEmbeddings
calls OpenAI; MockEmbeddings is for tests and costs nothing. Another provider
can replace OpenAI later by doing the same two things.

Nothing here logs or keeps the text it is given: a viewer's search is theirs.
Errors carry a short code from CODES, never the provider's own message, which
could quote the input or describe the account.
"""

import base64
import hashlib
import logging
import math
import random
import re
import struct
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

import openai

logger = logging.getLogger("veloraug.embeddings")

Purpose = Literal["query", "documents"]

# OpenAI's limits, from its API reference on 10 December 2026: 8,192 tokens an
# input, and 2,048 inputs and 300,000 tokens a request. A token is never
# shorter than one byte of UTF-8, so counting bytes keeps under both without
# a tokenizer.
MAX_INPUT_BYTES = 8_000
MAX_REQUEST_BYTES = 290_000
MAX_INPUTS_PER_REQUEST = 2_048

# Retries: the wait before retry n is random, up to BACKOFF_BASE * 2**n,
# never more than BACKOFF_CAP. Random ("full jitter") so that many failed
# requests don't all come back at the same moment.
BACKOFF_BASE_SECONDS = 0.5
BACKOFF_CAP_SECONDS = 8.0
# OpenAI may ask for a pause with Retry-After. Longer than this, the request
# is given up rather than holding the indexer.
MAX_RETRY_AFTER_SECONDS = 20.0

CODES = {
    "invalid_input": "The text can't be embedded.",
    "timeout": "The embedding provider took too long.",
    "unreachable": "The embedding provider couldn't be reached.",
    "rate_limited": "The embedding provider is limiting requests.",
    "quota": "The embedding provider's account has no credit left.",
    "unavailable": "The embedding provider had an error.",
    "refused": "The embedding provider refused the key.",
    "bad_request": "The embedding provider refused the request.",
    "invalid_response": "The embedding provider sent an unusable answer.",
    "budget": "The AI search budget is used up.",
}


class EmbeddingError(Exception):
    """An embedding failed. `code` is a key of CODES; `retryable` says
    whether trying again later could work. `tokens` and `requests` count what
    was spent before the failure, so it can still be accounted for."""

    def __init__(
        self,
        code: str,
        *,
        retryable: bool = False,
        retry_after: float | None = None,
        tokens: int = 0,
        requests: int = 0,
    ) -> None:
        if code not in CODES:
            raise ValueError(f"Unknown embedding error code {code!r}")
        super().__init__(CODES[code])
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after
        self.tokens = tokens
        self.requests = requests


@dataclass(frozen=True)
class Embeddings:
    """Vectors for the texts given, in the same order."""

    vectors: list[list[float]]
    model: str
    dimensions: int
    # Input tokens the provider billed, from its own count, retries included.
    tokens: int
    # Requests sent, retries included.
    requests: int


@dataclass(frozen=True)
class Attempt:
    """One request to the provider, for accounting. Never the text."""

    purpose: Purpose
    model: str
    inputs: int
    estimated_tokens: int
    # Billed tokens: the provider's count, or 0 when the request failed.
    tokens: int
    seconds: float
    # An EmbeddingError code, or None when it worked.
    error: str | None = None


class Meter(Protocol):
    """Sees every request. `allow` may refuse one before it is sent, by
    raising EmbeddingError("budget"); `record` is told how it went."""

    def allow(self, purpose: Purpose, estimated_tokens: int) -> None: ...

    def record(self, attempt: Attempt) -> None: ...


class EmbeddingProvider(Protocol):
    model: str
    dimensions: int

    def embed_query(self, text: str) -> Embeddings:
        """One search's vector. Quick: one try, a short timeout."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> Embeddings:
        """Many catalogue texts' vectors, in batches, with retries."""
        ...


def estimate_tokens(texts: Sequence[str]) -> int:
    """A rough count before sending, for dry runs and budget checks: about
    four bytes a token in English. What is billed is the provider's count."""
    return sum(max(1, math.ceil(len(text.encode("utf-8")) / 4)) for text in texts)


def cost_usd(tokens: int, price_per_mtok_usd: float) -> float:
    """What `tokens` input tokens cost at a price per million tokens."""
    return tokens * price_per_mtok_usd / 1_000_000


def backoff_seconds(retry: int, rand: Callable[[], float] = random.random) -> float:
    """The wait before retry number `retry` (0 for the first)."""
    return rand() * min(BACKOFF_CAP_SECONDS, BACKOFF_BASE_SECONDS * 2**retry)


def check_texts(texts: Sequence[str]) -> None:
    """Refuses what no provider would take: an empty text or a huge one."""
    if isinstance(texts, str):
        raise EmbeddingError("invalid_input")
    for text in texts:
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text.encode("utf-8")) > MAX_INPUT_BYTES
        ):
            raise EmbeddingError("invalid_input")


def batches(texts: Sequence[str], size: int) -> list[list[str]]:
    """Consecutive groups of at most `size` texts, each under the provider's
    per-request limits."""
    size = min(size, MAX_INPUTS_PER_REQUEST)
    groups: list[list[str]] = []
    current: list[str] = []
    current_bytes = 0
    for text in texts:
        length = len(text.encode("utf-8"))
        if current and (
            len(current) == size or current_bytes + length > MAX_REQUEST_BYTES
        ):
            groups.append(current)
            current, current_bytes = [], 0
        current.append(text)
        current_bytes += length
    if current:
        groups.append(current)
    return groups


def check_vectors(vectors: list[list[float]], count: int, dimensions: int) -> None:
    """Every vector there, the right length, made of real numbers."""
    if len(vectors) != count:
        raise EmbeddingError("invalid_response")
    for vector in vectors:
        if len(vector) != dimensions or not all(math.isfinite(x) for x in vector):
            raise EmbeddingError("invalid_response")
        if not any(vector):
            raise EmbeddingError("invalid_response")


def decode_base64(data: str, dimensions: int) -> list[float]:
    """OpenAI's base64 form: little-endian 32-bit floats. About a quarter the
    size of the same vector as JSON numbers, so quicker to receive."""
    try:
        raw = base64.b64decode(data, validate=True)
    except (ValueError, TypeError):
        raise EmbeddingError("invalid_response") from None
    if len(raw) != 4 * dimensions:
        raise EmbeddingError("invalid_response")
    return list(struct.unpack(f"<{dimensions}f", raw))


def _retry_after(error: openai.APIStatusError) -> float | None:
    headers = error.response.headers
    for name, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        value = headers.get(name)
        if value is None:
            continue
        try:
            seconds = float(value) * scale
        except ValueError:
            continue
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
    return None


def classify(error: Exception) -> EmbeddingError:
    """The provider's exception, as one of ours. Its message is dropped."""
    # APITimeoutError is a kind of APIConnectionError, so it comes first.
    if isinstance(error, openai.APITimeoutError):
        return EmbeddingError("timeout", retryable=True)
    if isinstance(error, openai.APIConnectionError):
        return EmbeddingError("unreachable", retryable=True)
    if isinstance(error, openai.RateLimitError):
        # 429 also means the account has run out of credit: no use retrying.
        if getattr(error, "code", None) == "insufficient_quota":
            return EmbeddingError("quota")
        return EmbeddingError(
            "rate_limited", retryable=True, retry_after=_retry_after(error)
        )
    if isinstance(error, openai.AuthenticationError | openai.PermissionDeniedError):
        return EmbeddingError("refused")
    if isinstance(error, openai.InternalServerError):
        return EmbeddingError("unavailable", retryable=True)
    if isinstance(error, openai.APIStatusError):
        return EmbeddingError("bad_request")
    if isinstance(error, openai.APIResponseValidationError):
        return EmbeddingError("invalid_response")
    return EmbeddingError("unavailable")


class OpenAIEmbeddings:
    """OpenAI's embeddings endpoint, through the official SDK.

    The SDK's own retries are off: retries here are counted, bounded and
    seen by the meter, so none can be spent without being accounted for.
    """

    def __init__(
        self,
        api_key: str,
        *,
        model: str,
        dimensions: int,
        query_timeout: float,
        index_timeout: float,
        max_retries: int,
        batch_size: int,
        meter: Meter | None = None,
        client=None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.model = model
        self.dimensions = dimensions
        self.query_timeout = query_timeout
        self.index_timeout = index_timeout
        self.max_retries = max_retries
        self.batch_size = batch_size
        self.meter = meter
        self._sleep, self._rand, self._clock = sleep, rand, clock
        # The client keeps the key. Nothing here prints or logs the client.
        self._client = client or openai.OpenAI(
            api_key=api_key, max_retries=0, timeout=index_timeout
        )

    def __repr__(self) -> str:
        return f"OpenAIEmbeddings(model={self.model!r}, dimensions={self.dimensions})"

    def embed_query(self, text: str) -> Embeddings:
        check_texts([text])
        vectors, tokens, requests = self._send(
            [text], "query", timeout=self.query_timeout, retries=0
        )
        return Embeddings(vectors, self.model, self.dimensions, tokens, requests)

    def embed_documents(self, texts: Sequence[str]) -> Embeddings:
        check_texts(texts)
        vectors: list[list[float]] = []
        tokens = requests = 0
        for group in batches(texts, self.batch_size):
            try:
                got, spent, sent = self._send(
                    group,
                    "documents",
                    timeout=self.index_timeout,
                    retries=self.max_retries,
                )
            except EmbeddingError as error:
                error.tokens += tokens
                error.requests += requests
                raise
            vectors.extend(got)
            tokens += spent
            requests += sent
        return Embeddings(vectors, self.model, self.dimensions, tokens, requests)

    def _send(
        self, texts: list[str], purpose: Purpose, *, timeout: float, retries: int
    ) -> tuple[list[list[float]], int, int]:
        """One batch, tried at most 1 + `retries` times. The vectors, the
        billed tokens and the number of requests."""
        estimated = estimate_tokens(texts)
        tokens = 0
        for attempt in range(retries + 1):
            if self.meter is not None:
                try:
                    self.meter.allow(purpose, estimated)
                except EmbeddingError as refused:
                    refused.tokens += tokens
                    refused.requests += attempt
                    raise
            started = self._clock()
            try:
                vectors, spent = self._call(texts, timeout)
            except EmbeddingError as error:
                self._record(purpose, texts, estimated, 0, started, error.code)
                logger.warning(
                    "Embedding %s failed: %s (attempt %d of %d)",
                    purpose,
                    error.code,
                    attempt + 1,
                    retries + 1,
                )
                wait = self._wait(error, attempt, retries)
                if wait is None:
                    error.requests = attempt + 1
                    error.tokens = tokens
                    raise error from None
                self._sleep(wait)
                continue
            tokens += spent
            self._record(purpose, texts, estimated, spent, started, None)
            return vectors, tokens, attempt + 1
        raise AssertionError("unreachable")  # pragma: no cover

    def _wait(self, error: EmbeddingError, attempt: int, retries: int) -> float | None:
        """How long to wait before trying again, or None to give up."""
        if not error.retryable or attempt >= retries:
            return None
        if error.retry_after is not None:
            if error.retry_after > MAX_RETRY_AFTER_SECONDS:
                return None
            return error.retry_after
        return backoff_seconds(attempt, self._rand)

    def _call(self, texts: list[str], timeout: float) -> tuple[list[list[float]], int]:
        try:
            response = self._client.embeddings.create(
                input=texts,
                model=self.model,
                dimensions=self.dimensions,
                encoding_format="base64",
                timeout=timeout,
            )
        except openai.OpenAIError as error:
            raise classify(error) from None
        try:
            rows = sorted(response.data, key=lambda row: row.index)
            if [row.index for row in rows] != list(range(len(texts))):
                raise EmbeddingError("invalid_response")
            vectors = [
                row.embedding
                if isinstance(row.embedding, list)
                else decode_base64(row.embedding, self.dimensions)
                for row in rows
            ]
            tokens = int(response.usage.total_tokens)
        except (AttributeError, TypeError, ValueError):
            raise EmbeddingError("invalid_response") from None
        check_vectors(vectors, len(texts), self.dimensions)
        if tokens < 0:
            raise EmbeddingError("invalid_response")
        return vectors, tokens

    def _record(
        self,
        purpose: Purpose,
        texts: list[str],
        estimated: int,
        tokens: int,
        started: float,
        error: str | None,
    ) -> None:
        if self.meter is None:
            return
        self.meter.record(
            Attempt(
                purpose=purpose,
                model=self.model,
                inputs=len(texts),
                estimated_tokens=estimated,
                tokens=tokens,
                seconds=max(0.0, self._clock() - started),
                error=error,
            )
        )


class UsageCounter:
    """Totals since the process started, kept in memory and safe across
    threads. The lasting, shared ledger that enforces the budget comes in
    Phase 6; this one only counts."""

    def __init__(self, price_per_mtok_usd: float) -> None:
        self.price_per_mtok_usd = price_per_mtok_usd
        self._lock = threading.Lock()
        self._totals: dict[str, int] = {}

    def allow(self, purpose: Purpose, estimated_tokens: int) -> None:
        return None

    def record(self, attempt: Attempt) -> None:
        with self._lock:
            for name, value in (
                (f"{attempt.purpose}.requests", 1),
                (f"{attempt.purpose}.tokens", attempt.tokens),
                (f"{attempt.purpose}.failures", 1 if attempt.error else 0),
            ):
                self._totals[name] = self._totals.get(name, 0) + value

    def totals(self) -> dict[str, int]:
        with self._lock:
            return dict(self._totals)

    def cost_usd(self) -> float:
        totals = self.totals()
        tokens = totals.get("query.tokens", 0) + totals.get("documents.tokens", 0)
        return cost_usd(tokens, self.price_per_mtok_usd)


_WORD = re.compile(r"\w+", re.UNICODE)


class MockEmbeddings:
    """A free, offline provider for tests. Each word is hashed to a few
    positions in the vector, and the vector is scaled to length 1, so texts
    that share words get similar vectors: enough to test ranking code, not
    a model of meaning. The same text always gets the same vector.

    `failures` are raised, in order, by the next calls, to test what
    happens when the provider fails.
    """

    def __init__(
        self,
        *,
        model: str = "mock-embedding",
        dimensions: int = 64,
        failures: Sequence[EmbeddingError] = (),
        meter: Meter | None = None,
    ) -> None:
        self.model = model
        self.dimensions = dimensions
        self.failures = list(failures)
        self.meter = meter
        self.calls: list[tuple[Purpose, int]] = []
        self._lock = threading.Lock()

    def embed_query(self, text: str) -> Embeddings:
        return self._embed([text], "query")

    def embed_documents(self, texts: Sequence[str]) -> Embeddings:
        return self._embed(list(texts), "documents")

    def vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in _WORD.findall(text.lower()):
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            for i in range(0, 12, 3):
                position = int.from_bytes(digest[i : i + 2], "big") % self.dimensions
                vector[position] += 1.0 if digest[i + 2] % 2 else -1.0
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0:
            vector[0], norm = 1.0, 1.0
        return [x / norm for x in vector]

    def _embed(self, texts: list[str], purpose: Purpose) -> Embeddings:
        check_texts(texts)
        estimated = estimate_tokens(texts)
        if self.meter is not None:
            self.meter.allow(purpose, estimated)
        with self._lock:
            self.calls.append((purpose, len(texts)))
            failure = self.failures.pop(0) if self.failures else None
        tokens = sum(len(_WORD.findall(text)) or 1 for text in texts)
        if self.meter is not None:
            self.meter.record(
                Attempt(
                    purpose=purpose,
                    model=self.model,
                    inputs=len(texts),
                    estimated_tokens=estimated,
                    tokens=0 if failure else tokens,
                    seconds=0.0,
                    error=failure.code if failure else None,
                )
            )
        if failure is not None:
            raise failure
        vectors = [self.vector(text) for text in texts]
        return Embeddings(vectors, self.model, self.dimensions, tokens, 1)


def make_provider(settings, meter: Meter | None = None) -> EmbeddingProvider | None:
    """The provider the settings describe, or None without a key."""
    if settings.openai_api_key is None:
        return None
    return OpenAIEmbeddings(
        settings.openai_api_key.get_secret_value(),
        model=settings.openai_embedding_model,
        dimensions=settings.openai_embedding_dimensions,
        query_timeout=settings.embedding_query_timeout_seconds,
        index_timeout=settings.embedding_index_timeout_seconds,
        max_retries=settings.embedding_max_retries,
        batch_size=settings.embedding_batch_size,
        meter=meter,
    )
