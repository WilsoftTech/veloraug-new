"""The embedding providers, Phase 1 of docs/ai-search/.

The OpenAI tests drive the real SDK through a fake HTTP transport: nothing
is sent to OpenAI, no key is needed and nothing is spent.
"""

import base64
import json
import logging
import math
import struct

import httpx2
import openai
import pytest

from app import embeddings
from app.config import Settings
from app.embeddings import (
    CODES,
    Attempt,
    EmbeddingError,
    MockEmbeddings,
    OpenAIEmbeddings,
    UsageCounter,
)

KEY = "sk-test-not-a-real-key-123456"
DIMS = 4


def encoded(vector):
    return base64.b64encode(struct.pack(f"<{len(vector)}f", *vector)).decode()


def unit(i, dims=DIMS):
    return [1.0 if j == i % dims else 0.0 for j in range(dims)]


def answer(count, tokens=5, order=None, dims=DIMS):
    order = order if order is not None else range(count)
    return httpx2.Response(
        200,
        json={
            "object": "list",
            "model": "text-embedding-3-small",
            "data": [
                {"object": "embedding", "index": i, "embedding": encoded(unit(i, dims))}
                for i in order
            ],
            "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
        },
    )


def failure(status, code=None, message="Provider says: secret detail", headers=None):
    return httpx2.Response(
        status,
        headers=headers or {},
        json={"error": {"message": message, "type": "x", "code": code}},
    )


class FakeOpenAI:
    """Answers each request with the next of `replies`: a response, or an
    exception to raise as the transport would."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list[dict] = []

    def __call__(self, request):
        self.requests.append(json.loads(request.content))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            return reply(self.requests[-1])
        return reply


def provider(fake, *, meter=None, max_retries=2, batch_size=32, dims=DIMS):
    sleeps: list[float] = []
    client = openai.OpenAI(
        api_key=KEY,
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(fake)),
    )
    made = OpenAIEmbeddings(
        KEY,
        model="text-embedding-3-small",
        dimensions=dims,
        query_timeout=1.5,
        index_timeout=10,
        max_retries=max_retries,
        batch_size=batch_size,
        meter=meter,
        client=client,
        sleep=sleeps.append,
        rand=lambda: 0.5,
    )
    return made, sleeps


def echo(tokens=3):
    """Answers with one vector per input, in order."""
    return lambda body: answer(len(body["input"]), tokens)


# --- OpenAI: what is sent and what comes back --------------------------------


def test_a_query_sends_the_model_dimensions_and_base64_and_is_decoded():
    fake = FakeOpenAI(answer(1, tokens=4))
    made, sleeps = provider(fake)

    got = made.embed_query("movies about prison escapes")

    assert fake.requests == [
        {
            "input": ["movies about prison escapes"],
            "model": "text-embedding-3-small",
            "dimensions": DIMS,
            "encoding_format": "base64",
        }
    ]
    assert got.vectors == [[1.0, 0.0, 0.0, 0.0]]
    assert (got.model, got.dimensions, got.tokens, got.requests) == (
        "text-embedding-3-small",
        DIMS,
        4,
        1,
    )
    assert sleeps == []


def test_rows_are_put_back_in_the_order_of_the_texts():
    fake = FakeOpenAI(answer(3, order=[2, 0, 1]))
    made, _ = provider(fake)

    got = made.embed_documents(["a", "b", "c"])

    assert got.vectors == [unit(0), unit(1), unit(2)]


def test_documents_go_in_batches_and_their_tokens_add_up():
    fake = FakeOpenAI(echo(7), echo(7), echo(3))
    made, _ = provider(fake, batch_size=2)

    got = made.embed_documents(["a", "b", "c", "d", "e"])

    assert [len(body["input"]) for body in fake.requests] == [2, 2, 1]
    assert len(got.vectors) == 5
    assert (got.tokens, got.requests) == (17, 3)


def test_no_documents_need_no_request():
    fake = FakeOpenAI()
    made, _ = provider(fake)

    got = made.embed_documents([])

    assert (got.vectors, got.tokens, got.requests) == ([], 0, 0)
    assert fake.requests == []


def test_batches_keep_under_the_request_size_limit():
    big = "x" * 7_000
    groups = embeddings.batches([big] * 100, 256)

    assert all(
        sum(len(text) for text in group) <= embeddings.MAX_REQUEST_BYTES
        for group in groups
    )
    assert sum(len(group) for group in groups) == 100
    assert embeddings.batches(["a"] * 5000, 4096)[0] == ["a"] * 2048


# --- OpenAI: retries -----------------------------------------------------------


def test_a_query_is_tried_once_and_then_gives_up():
    fake = FakeOpenAI(httpx2.ReadTimeout("slow"))
    made, sleeps = provider(fake)

    with pytest.raises(EmbeddingError) as raised:
        made.embed_query("korean detective series")

    assert raised.value.code == "timeout"
    assert raised.value.retryable
    assert raised.value.requests == 1
    assert len(fake.requests) == 1
    assert sleeps == []


def test_documents_retry_server_errors_after_a_random_growing_wait():
    fake = FakeOpenAI(failure(500), failure(503), echo(9))
    made, sleeps = provider(fake)

    got = made.embed_documents(["a", "b"])

    # rand() is 0.5: half of 0.5 s, then half of 1 s.
    assert sleeps == [0.25, 0.5]
    assert (got.tokens, got.requests) == (9, 3)


def test_retries_are_bounded():
    fake = FakeOpenAI(failure(500), failure(500), failure(500), echo())
    made, sleeps = provider(fake, max_retries=2)

    with pytest.raises(EmbeddingError) as raised:
        made.embed_documents(["a"])

    assert raised.value.code == "unavailable"
    assert raised.value.requests == 3
    assert len(fake.requests) == 3
    assert len(sleeps) == 2


def test_the_backoff_grows_and_is_capped():
    assert embeddings.backoff_seconds(0, lambda: 1.0) == 0.5
    assert embeddings.backoff_seconds(3, lambda: 1.0) == 4.0
    assert embeddings.backoff_seconds(10, lambda: 1.0) == embeddings.BACKOFF_CAP_SECONDS
    assert embeddings.backoff_seconds(10, lambda: 0.0) == 0.0


def test_a_rate_limit_waits_as_long_as_openai_asks():
    fake = FakeOpenAI(failure(429, headers={"retry-after-ms": "1500"}), echo())
    made, sleeps = provider(fake)

    made.embed_documents(["a"])

    assert sleeps == [1.5]


def test_a_rate_limit_asking_for_too_long_a_pause_gives_up():
    fake = FakeOpenAI(failure(429, headers={"retry-after": "120"}), echo())
    made, sleeps = provider(fake)

    with pytest.raises(EmbeddingError) as raised:
        made.embed_documents(["a"])

    assert raised.value.code == "rate_limited"
    assert sleeps == []
    assert len(fake.requests) == 1


@pytest.mark.parametrize(
    ("reply", "code"),
    [
        (failure(429, code="insufficient_quota"), "quota"),
        (failure(401, code="invalid_api_key"), "refused"),
        (failure(403), "refused"),
        (failure(400), "bad_request"),
        (failure(404), "bad_request"),
    ],
)
def test_errors_that_retrying_cant_fix_are_not_retried(reply, code):
    fake = FakeOpenAI(reply, echo())
    made, sleeps = provider(fake)

    with pytest.raises(EmbeddingError) as raised:
        made.embed_documents(["a"])

    assert raised.value.code == code
    assert not raised.value.retryable
    assert len(fake.requests) == 1
    assert sleeps == []


def test_a_connection_failure_is_retried():
    fake = FakeOpenAI(httpx2.ConnectError("no route"), echo())
    made, sleeps = provider(fake)

    made.embed_documents(["a"])

    assert len(sleeps) == 1


def test_a_failure_part_way_through_still_counts_what_was_spent():
    fake = FakeOpenAI(echo(7), failure(400))
    made, _ = provider(fake, batch_size=1)

    with pytest.raises(EmbeddingError) as raised:
        made.embed_documents(["a", "b"])

    assert (raised.value.tokens, raised.value.requests) == (7, 2)


# --- OpenAI: answers that can't be used --------------------------------------


def _body(data, usage=None):
    return httpx2.Response(
        200,
        json={
            "object": "list",
            "model": "m",
            "data": data,
            **({"usage": usage} if usage is not False else {}),
        },
    )


GOOD_USAGE = {"prompt_tokens": 1, "total_tokens": 1}


@pytest.mark.parametrize(
    "reply",
    [
        _body([], GOOD_USAGE),
        _body([{"index": 0, "embedding": encoded([1.0, 0.0])}], GOOD_USAGE),
        _body([{"index": 0, "embedding": encoded([math.nan, 0, 0, 1])}], GOOD_USAGE),
        _body([{"index": 0, "embedding": encoded([0.0, 0, 0, 0])}], GOOD_USAGE),
        _body([{"index": 0, "embedding": "not base64!"}], GOOD_USAGE),
        _body([{"index": 3, "embedding": encoded(unit(0))}], GOOD_USAGE),
        _body([{"index": 0, "embedding": encoded(unit(0))}], False),
        _body(
            [{"index": 0, "embedding": encoded(unit(0))}],
            {"prompt_tokens": -1, "total_tokens": -1},
        ),
    ],
    ids=[
        "none",
        "short",
        "nan",
        "zero",
        "garbled",
        "wrong-index",
        "no-usage",
        "negative-usage",
    ],
)
def test_an_unusable_answer_is_refused(reply):
    made, _ = provider(FakeOpenAI(reply))

    with pytest.raises(EmbeddingError) as raised:
        made.embed_query("a")

    assert raised.value.code == "invalid_response"


def test_float_vectors_are_accepted_too():
    reply = _body([{"index": 0, "embedding": [0.0, 1.0, 0.0, 0.0]}], GOOD_USAGE)
    made, _ = provider(FakeOpenAI(reply))

    assert made.embed_query("a").vectors == [[0.0, 1.0, 0.0, 0.0]]


@pytest.mark.parametrize(
    "texts",
    [[""], ["   "], ["x" * (embeddings.MAX_INPUT_BYTES + 1)], ["ok", 5], "a string"],
    ids=["empty", "blank", "too-long", "not-text", "bare-string"],
)
def test_text_no_provider_would_take_is_refused_before_sending(texts):
    fake = FakeOpenAI()
    made, _ = provider(fake)

    with pytest.raises(EmbeddingError) as raised:
        made.embed_documents(texts)

    assert raised.value.code == "invalid_input"
    assert fake.requests == []


def test_too_long_is_counted_in_bytes_not_letters():
    # 3,000 letters of Devanagari are 9,000 bytes.
    with pytest.raises(EmbeddingError):
        embeddings.check_texts(["त" * 3000])
    embeddings.check_texts(["a" * embeddings.MAX_INPUT_BYTES])


# --- OpenAI: secrets and privacy ------------------------------------------------


def test_the_key_and_the_providers_words_never_reach_an_error(caplog):
    fake = FakeOpenAI(failure(401, message=f"Incorrect API key provided: {KEY}"))
    made, _ = provider(fake)

    with caplog.at_level(logging.DEBUG), pytest.raises(EmbeddingError) as raised:
        made.embed_query("a")

    assert str(raised.value) == CODES["refused"]
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__
    assert KEY not in caplog.text
    assert KEY not in repr(made)


def test_the_search_text_is_never_logged(caplog):
    fake = FakeOpenAI(failure(500), failure(500), failure(500))
    made, _ = provider(fake)

    with caplog.at_level(logging.DEBUG), pytest.raises(EmbeddingError):
        made.embed_documents(["my phone is 0772000000"])

    assert "0772000000" not in caplog.text
    assert "unavailable" in caplog.text


# --- Accounting -----------------------------------------------------------------


class RecordingMeter:
    def __init__(self, refuse=False):
        self.refuse = refuse
        self.allowed: list[tuple[str, int]] = []
        self.attempts: list[Attempt] = []

    def allow(self, purpose, estimated_tokens):
        if self.refuse:
            raise EmbeddingError("budget")
        self.allowed.append((purpose, estimated_tokens))

    def record(self, attempt):
        self.attempts.append(attempt)


def test_the_meter_sees_every_attempt_but_never_the_text():
    meter = RecordingMeter()
    fake = FakeOpenAI(failure(500), echo(6))
    made, _ = provider(fake, meter=meter)

    made.embed_documents(["action movies about revenge"])

    assert [purpose for purpose, _ in meter.allowed] == ["documents", "documents"]
    assert [(a.tokens, a.error, a.inputs) for a in meter.attempts] == [
        (0, "unavailable", 1),
        (6, None, 1),
    ]
    assert all(
        "revenge" not in repr(attempt) for attempt in meter.attempts
    )  # only counts


def test_a_meter_can_stop_a_request_before_it_is_sent():
    fake = FakeOpenAI(echo())
    made, _ = provider(fake, meter=RecordingMeter(refuse=True))

    with pytest.raises(EmbeddingError) as raised:
        made.embed_query("a")

    assert raised.value.code == "budget"
    assert fake.requests == []


def test_the_usage_counter_adds_up_tokens_and_cost():
    counter = UsageCounter(price_per_mtok_usd=0.02)
    fake = FakeOpenAI(echo(1_000_000), failure(400))
    made, _ = provider(fake, meter=counter)

    made.embed_documents(["a"])
    with pytest.raises(EmbeddingError):
        made.embed_query("b")

    assert counter.totals() == {
        "documents.requests": 1,
        "documents.tokens": 1_000_000,
        "documents.failures": 0,
        "query.requests": 1,
        "query.tokens": 0,
        "query.failures": 1,
    }
    assert counter.cost_usd() == pytest.approx(0.02)


def test_cost_and_token_estimates():
    assert embeddings.cost_usd(29_000, 0.02) == pytest.approx(0.00058)
    assert embeddings.cost_usd(0, 0.02) == 0
    assert embeddings.estimate_tokens(["abcd" * 10, "a"]) == 11


def test_an_unknown_error_code_is_a_bug():
    with pytest.raises(ValueError):
        EmbeddingError("nope")


# --- The mock provider ----------------------------------------------------------


def _cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_the_mock_is_deterministic_and_unit_length():
    mock = MockEmbeddings(dimensions=64)

    first = mock.embed_query("Prison escape thriller").vectors[0]
    again = MockEmbeddings(dimensions=64).embed_query("Prison escape thriller")

    assert first == again.vectors[0]
    assert math.isclose(math.sqrt(sum(x * x for x in first)), 1.0)
    assert len(first) == 64


def test_the_mock_finds_texts_that_share_words_closer():
    mock = MockEmbeddings(dimensions=256)
    query, near, far = mock.embed_documents(
        [
            "prison escape",
            "Two men plan a daring prison escape.",
            "A romantic comedy about a wedding planner.",
        ]
    ).vectors

    assert _cosine(query, near) > _cosine(query, far)


def test_the_mock_can_fail_on_request_and_be_metered():
    meter = RecordingMeter()
    mock = MockEmbeddings(failures=[EmbeddingError("timeout")], meter=meter)

    with pytest.raises(EmbeddingError):
        mock.embed_query("a")
    assert mock.embed_query("a").tokens == 1

    assert [a.error for a in meter.attempts] == ["timeout", None]
    assert mock.calls == [("query", 1), ("query", 1)]


# --- Building the provider from the settings ----------------------------------


def test_no_key_means_no_provider():
    assert embeddings.make_provider(Settings()) is None


def test_the_settings_build_an_openai_provider():
    settings = Settings(
        openai_api_key=KEY,
        openai_embedding_dimensions=512,
        embedding_query_timeout_seconds=1.0,
        embedding_max_retries=1,
    )

    made = embeddings.make_provider(settings)

    assert isinstance(made, OpenAIEmbeddings)
    assert (made.model, made.dimensions) == ("text-embedding-3-small", 512)
    assert (made.query_timeout, made.max_retries) == (1.0, 1)
    assert KEY not in repr(made)


# --- The owner's live check, without going live --------------------------------


def test_the_live_check_reports_without_the_key(capsys):
    from scripts import check_embeddings

    settings = Settings(openai_api_key=KEY, openai_embedding_dimensions=64)
    code = check_embeddings.main(settings, MockEmbeddings(dimensions=64))

    printed = capsys.readouterr().out
    assert code == 0
    assert "Dimensions: 64" in printed
    assert "Vector length: 1.0000" in printed
    assert KEY not in printed


def test_the_live_check_explains_a_missing_key_or_a_failure(capsys):
    from scripts import check_embeddings

    assert check_embeddings.main(Settings()) == 1
    failing = MockEmbeddings(failures=[EmbeddingError("refused")])
    assert check_embeddings.main(Settings(openai_api_key=KEY), failing) == 1

    printed = capsys.readouterr().out
    assert "VELORAUG_OPENAI_API_KEY" in printed
    assert "Failed: refused" in printed
    assert KEY not in printed
