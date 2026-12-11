"""AI search Phase 10: the relevance benchmark.

The metrics and the report need no database. The database tests check that
the benchmark ranks exactly as the API does, using test_search's films.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from app.embeddings import EmbeddingError, Embeddings, MockEmbeddings
from app.query_vectors import QueryVector
from app.search import search_editions
from tests.db_support import needs_database
from tests.test_admin import owner  # noqa: F401
from tests.test_categories import clean_categories  # noqa: F401
from tests.test_search import DIMS, database, films, mock  # noqa: F401

ROOT = Path(__file__).resolve().parents[3]
SEMANTIC = ROOT / "evaluations" / "semantic_search"


def _load(name):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SEMANTIC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


evaltool = _load("evaltool")
bench = _load("benchmark")


# --- metrics ---


def test_gain_makes_a_three_worth_more_than_a_two_and_a_one():
    assert bench.gain(3) > bench.gain(2) + bench.gain(1)
    assert bench.gain(0) == 0


def test_ndcg_is_one_for_the_ideal_order_and_less_otherwise():
    qrels = {"a": 3, "b": 2, "c": 1}
    assert bench.ndcg(["a", "b", "c"], qrels) == pytest.approx(1.0)
    assert bench.ndcg(["c", "b", "a"], qrels) < 1.0
    assert bench.ndcg(["x", "a"], qrels) < bench.ndcg(["a", "x"], qrels)
    assert bench.ndcg([], qrels) == 0.0


def test_ndcg_only_counts_the_top_ten():
    qrels = {"a": 3}
    assert bench.ndcg([f"x{i}" for i in range(10)] + ["a"], qrels) == 0.0


def test_a_query_with_nothing_relevant_has_no_ndcg_recall_or_mrr():
    qrels = {"a": 0, "b": 0}
    assert bench.ndcg(["a"], qrels) is None
    assert bench.recall(["a"], qrels) is None
    assert bench.reciprocal_rank(["a"], qrels) is None


def test_recall_and_mrr_count_grades_two_and_three():
    qrels = {"a": 3, "b": 2, "c": 1}
    assert bench.recall(["c", "b"], qrels) == 0.5
    assert bench.reciprocal_rank(["c", "b", "a"], qrels) == 0.5
    assert bench.reciprocal_rank(["c"], qrels) == 0.0


def test_judged_is_the_share_of_the_top_ten_anyone_graded():
    assert bench.judged(["a", "x", "b", "y"], {"a": 0, "b": 3}) == 0.5
    assert bench.judged([], {"a": 3}) is None


def test_two_judges_grades_are_averaged_and_rounded_down():
    rows = [
        {"query_id": "q1", "edition_id": "a", "grade": 3},
        {"query_id": "q1", "edition_id": "a", "grade": 2},
        {"query_id": "q1", "edition_id": "b", "grade": 1},
    ]
    assert bench.qrels_by_query(rows) == {"q1": {"a": 2, "b": 1}}


def test_the_bootstrap_interval_is_reproducible_and_holds_the_mean():
    diffs = [0.1, 0.3, -0.05, 0.2, 0.0, 0.15, 0.25, -0.1]
    low, high = bench.bootstrap_interval(diffs, samples=2000)
    assert low < sum(diffs) / len(diffs) < high
    assert bench.bootstrap_interval(diffs, samples=2000) == (low, high)
    assert bench.bootstrap_interval([0.1]) is None


def test_compare_pairs_queries_and_counts_wins():
    base = {"q1": 0.5, "q2": 1.0, "q3": None, "q4": 0.2}
    other = {"q1": 0.75, "q2": 1.0, "q3": 0.9, "q4": 0.1}
    c = bench.compare(base, other)
    assert c.queries == 3  # q3 has no baseline score
    assert (c.wins, c.losses, c.ties) == (1, 1, 1)
    assert c.relative == pytest.approx((0.6166667 - 0.5666667) / 0.5666667, rel=1e-4)


# --- embeddings ---


class PaidProvider:
    """Stands in for OpenAI: counts the texts it is asked for."""

    model, dimensions = "text-embedding-3-small", 4

    def __init__(self):
        self.asked = []

    def embed_documents(self, texts):
        self.asked += list(texts)
        return Embeddings([[1.0, 0.0, 0.0, 0.0]] * len(texts), self.model, 4, 1, 1)


def test_no_paid_call_is_made_without_spend(tmp_path):
    store = bench.VectorStore(tmp_path, "text-embedding-3-small", 4)
    provider = PaidProvider()
    with pytest.raises(bench.BenchmarkError, match="--spend"):
        bench.embed_all(
            ["a", "b"], store, provider, spend=False, price_per_mtok_usd=0.02
        )
    assert provider.asked == []


def test_paid_vectors_are_kept_and_not_bought_twice(tmp_path):
    store = bench.VectorStore(tmp_path, "text-embedding-3-small", 4)
    provider = PaidProvider()
    found = bench.embed_all(
        ["a", "b", "a"], store, provider, spend=True, price_per_mtok_usd=0.02
    )
    assert provider.asked == ["a", "b"]
    assert found["a"] == [1.0, 0.0, 0.0, 0.0]
    again = bench.VectorStore(tmp_path, "text-embedding-3-small", 4)
    bench.embed_all(["a", "b"], again, provider, spend=False, price_per_mtok_usd=0.02)
    assert provider.asked == ["a", "b"]


def test_the_mock_provider_needs_no_spend(tmp_path):
    store = bench.VectorStore(tmp_path, "mock-embedding", 64)
    found = bench.embed_all(
        ["war film"],
        store,
        MockEmbeddings(dimensions=64),
        spend=False,
        price_per_mtok_usd=0.02,
    )
    assert len(found["war film"]) == 64
    assert not store.path.exists()  # mock vectors aren't worth keeping


def test_stored_queries_fail_like_a_provider_when_a_text_is_missing():
    stored = bench.StoredQueries("m", 4, {"known": [1.0, 0, 0, 0]})
    assert stored.embed_query("known").vectors == [[1.0, 0, 0, 0]]
    with pytest.raises(EmbeddingError):
        stored.embed_query("unknown")


# --- the held-out set ---


def test_the_held_out_set_needs_final_and_a_freeze():
    dataset = evaltool.load(evaltool.DEFAULT_DATASET)
    bench.check_split(dataset, "tuning", final=False)
    with pytest.raises(bench.BenchmarkError, match="--final"):
        bench.check_split(dataset, "heldout", final=False)
    with pytest.raises(bench.BenchmarkError, match="freeze"):
        bench.check_split(dataset, "heldout", final=True)


# --- the report ---


def fake_run(answers, qrels, types):
    queries = [{"id": q, "type": types[q], "text": q, "intent": ""} for q in qrels]
    systems = list(answers)
    return bench.Run(
        split="tuning",
        queries=queries,
        skipped=2,
        qrels=qrels,
        systems=systems,
        answers={
            s: {q: bench.Answer(r, "embedded") for q, r in a.items()}
            for s, a in answers.items()
        },
        provider="mock",
        model="mock-embedding",
        catalogue_size=210,
        min_similarity=[0.25],
        taken_at="2026-12-11 12:00 UTC",
    )


def test_the_report_compares_with_today_and_checks_the_gates():
    qrels = {
        "q1": {"dunkirk": 3},
        "q2": {"dont": 3, "dont2": 1},
        "q3": {"ghost": 3, "evil": 2},
        "q4": {"x": 0},
    }
    types = {
        "q1": "exact_title",
        "q2": "punctuation_title",
        "q3": "descriptive",
        "q4": "no_answer",
    }
    run = fake_run(
        {
            "today": {"q1": ["dunkirk"], "q2": [], "q3": [], "q4": []},
            "lexical": {"q1": ["dunkirk"], "q2": ["dont"], "q3": ["evil"], "q4": []},
            "hybrid-1536": {
                "q1": ["runner", "dunkirk"],
                "q2": ["dont", "dont2"],
                "q3": ["ghost", "evil"],
                "q4": ["x", "y"],
            },
        },
        qrels,
        types,
    )
    text = bench.report(run)
    assert "Mock embeddings" in text
    assert "3 graded queries; 2 ready queries" not in text  # q4 counts too
    assert "4 graded queries; 2 ready queries not graded yet" in text
    assert "| hybrid-1536 | 1 of 2 | q1 |" in text  # lost Dunkirk's first place
    assert "| today | 0.0 |" in text and "| hybrid-1536 | 2.0 |" in text
    assert "hybrid-1536: nDCG@10" in text and "meets the +10% gate" in text
    data = bench.as_json(run)
    assert data["queries"][0]["results"]["today"]["nDCG@10"] == 1.0
    json.dumps(data)


def test_a_low_judged_share_is_flagged():
    run = fake_run(
        {"today": {"q1": ["a", "u1", "u2"]}, "lexical": {"q1": ["a"]}},
        {"q1": {"a": 3}},
        {"q1": "exact_title"},
    )
    assert "**Caution:** under 90% of the top 10 is graded for today." in bench.report(
        run
    )


# --- against a database ---


def dataset_for(tmp_path, made, owner_conn, queries, judgements):  # noqa: F811
    root = tmp_path / "v1"
    root.mkdir()
    rows = owner_conn.execute(
        "select e.id::text, e.kind, e.display_title, v.name from public.editions e "
        "left join public.vjs v on v.id = e.vj_id where e.id = any(%s)",
        (list(made.values()),),
    ).fetchall()
    catalogue = [
        {
            "edition_id": r[0],
            "kind": r[1],
            "title": r[2],
            "source_title": None,
            "vj": r[3],
            "year": None,
            "genres": [],
            "categories": [],
        }
        for r in rows
    ]
    evaltool.write_jsonl(root / "catalogue.jsonl", catalogue)
    evaltool.write_jsonl(root / "queries-tuning.jsonl", queries)
    evaltool.write_jsonl(root / "queries-heldout.jsonl", [])
    evaltool.write_jsonl(root / "judgements.jsonl", judgements)
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "version": "v1",
                "catalogue": {
                    "source": "test",
                    "taken_on": "2026-12-11",
                    "editions": len(catalogue),
                },
                "heldout": {"frozen": False, "sha256": None},
            }
        ),
        encoding="utf-8",
    )
    return evaltool.load(root)


def query(qid, text, kind="descriptive"):
    return {
        "id": qid,
        "text": text,
        "type": kind,
        "language": "en",
        "intent": "test",
        "origin": "owner",
        "approved_by": "owner",
        "reviewed_by": None,
    }


@needs_database
@pytest.mark.parametrize(
    "text", ["jail escape", "cars racing in rome", "a king at war", "spidr man", "zz"]
)
@pytest.mark.parametrize("mode", ["semantic", "hybrid"])
def test_distances_computed_here_rank_as_the_database_does(database, films, text, mode):  # noqa: F811
    """The benchmark's shortcut (distances from stored vectors, outside
    pgvector) must give the API's own answer."""
    provider = mock()
    vector = provider.vector(text)
    with database.anonymous() as conn:
        expected = search_editions(
            conn,
            text,
            limit=bench.K,
            offset=0,
            mode=mode,
            vector=QueryVector(vector, provider.model, provider.dimensions),
            min_similarity=0.1,
        )
        catalogue = bench.read_catalogue_for_run(conn)
        documents = {e: provider.vector(doc) for e, doc in catalogue.documents.items()}
        lexical = bench.search.read_candidates(conn, text)
        ranked = bench.search.rank(
            bench.with_distances(lexical, catalogue, vector, documents, 0.1),
            mode=mode,
            has_vector=True,
            min_similarity=0.1,
        )
    assert [str(c.id) for c in ranked[: bench.K]] == [str(s.id) for s in expected]


@needs_database
def test_a_whole_run_with_mock_embeddings(tmp_path, owner, database, films):  # noqa: F811
    queries = [
        query("q001", "fast x", "exact_title"),
        query("q002", "brothers escape from jail"),
        query("q003", "fa"),  # too short to embed
        query("q004", "pirates treasure"),  # not graded: left out
    ]
    judgements = [
        {
            "query_id": "q001",
            "edition_id": str(films["fast"]),
            "grade": 3,
            "judge": "owner",
            "judged_on": "2026-12-11",
        },
        {
            "query_id": "q002",
            "edition_id": str(films["prison"]),
            "grade": 3,
            "judge": "owner",
            "judged_on": "2026-12-11",
        },
        {
            "query_id": "q003",
            "edition_id": str(films["fast"]),
            "grade": 1,
            "judge": "owner",
            "judged_on": "2026-12-11",
        },
    ]
    dataset = dataset_for(tmp_path, films, owner, queries, judgements)
    run = bench.execute(
        database,
        dataset,
        "tuning",
        dimensions=[DIMS],
        thresholds=[0.1],
        provider_for=lambda d: MockEmbeddings(dimensions=d),
        store_for=lambda d: bench.VectorStore(tmp_path / "emb", "mock-embedding", d),
        model="mock-embedding",
        provider_name="mock",
    )
    assert [q["id"] for q in run.queries] == ["q001", "q002", "q003"]
    assert run.skipped == 1
    assert run.systems == ["today", "lexical", f"semantic-{DIMS}", f"hybrid-{DIMS}"]
    fast, prison = str(films["fast"]), str(films["prison"])
    assert run.answers["today"]["q001"].ranked == [fast]
    assert run.answers["today"]["q002"].ranked == []  # today needs a title word
    assert run.answers[f"hybrid-{DIMS}"]["q002"].ranked[0] == prison
    # The guards decide as in the API: a title and a short query aren't embedded.
    outcomes = {q: a.outcome for q, a in run.answers[f"hybrid-{DIMS}"].items()}
    assert outcomes == {"q001": "title", "q002": "embedded", "q003": "short"}
    # Hidden, stale and draft titles never appear, in any system.
    hidden = {str(films[k]) for k in ("hidden", "stale", "draft")}
    for by_query in run.answers.values():
        for found in by_query.values():
            assert not hidden & set(found.ranked)
    text = bench.report(run)
    assert "Mock embeddings" in text
    pairs = bench.unjudged_pairs(run, "owner", dataset)
    assert all(
        (q["id"], e) not in {(j["query_id"], j["edition_id"]) for j in judgements}
        for q, e in pairs
    )
