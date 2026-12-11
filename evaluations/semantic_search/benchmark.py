"""The AI search relevance benchmark: AI search Phase 10.

Runs the graded queries of the evaluation dataset (Phase 9) through each
search system and scores the answers against people's grades:

    today            what viewers get with AI search off (viewer.list_editions)
    lexical          AI search's lexical mode: exact, contains, trigram, words
    semantic-<d>     AI search's semantic mode: exact, then meaning, at d dims
    hybrid-<d>       AI search's hybrid mode, at d dimensions

Every system is the API's own code: the same SQL, the same rank(), and the
same Phase 5 guards (Searcher.lookup) deciding which queries are embedded.
Only the distance between a query and a title is computed here, from cached
embeddings, instead of in pgvector: the same cosine distance, so that 512,
768 and 1,536 dimensions can be compared without indexing the database
three times. A test checks that this gives the same ranking as the SQL.

Run from the repository root with the API's virtual environment:

    python evaluations/semantic_search/benchmark.py run --split tuning
    python evaluations/semantic_search/benchmark.py run --split tuning --spend
    python evaluations/semantic_search/benchmark.py pool --split tuning --judge owner
    python evaluations/semantic_search/benchmark.py run --split heldout --final

The database (VELORAUG_EVAL_DATABASE_URL, as veloraug_app) must have
migration 0029, for pg_trgm. OpenAI is called only with --spend, only for
texts not already in work/embeddings/, and the cost is printed first. The
key is read from VELORAUG_OPENAI_API_KEY. --provider mock runs everything
offline with meaningless vectors, to check the pipeline; its report says so.

The held-out set runs only with --final, and only once it is frozen.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import random
import sys
from array import array
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = HERE.parent.parent / "services" / "api"
for path in (str(API), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)

import evaltool  # noqa: E402

from app import search, viewer  # noqa: E402
from app.embeddings import (  # noqa: E402
    EmbeddingError,
    Embeddings,
    MockEmbeddings,
    OpenAIEmbeddings,
    UsageCounter,
    estimate_tokens,
)
from app.query_vectors import normalise_query  # noqa: E402
from app.search_index import build_document, read_catalogue  # noqa: E402

K = 10
RELEVANT = 2  # grade 2 or 3 counts as relevant for recall and MRR
DIMENSIONS = (512, 768, 1536)
MODEL = "text-embedding-3-small"
MIN_SIMILARITY = 0.25  # VELORAUG_SEMANTIC_SEARCH_MIN_SIMILARITY's default
MIN_LENGTH = 4  # VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH's default
BOOTSTRAP_SAMPLES = 10_000
GATE_RELATIVE_NDCG = 0.10  # audit, section 11
TITLE_TYPES = ("exact_title", "punctuation_title")


class BenchmarkError(Exception):
    pass


# --- metrics ---------------------------------------------------------------------


def gain(grade: int) -> float:
    """Exponential gain, as in Burges et al. (2005): a 3 is worth more than
    a 2 and a 1 together, so getting the right title first matters most."""
    return 2.0**grade - 1.0


def dcg(grades: Sequence[int]) -> float:
    return sum(gain(g) / math.log2(i + 2) for i, g in enumerate(grades))


def ndcg(ranked: Sequence[str], qrels: dict[str, int], k: int = K) -> float | None:
    """None when nothing is relevant: a perfect answer can't be told apart
    from a useless one, so the query says nothing about nDCG."""
    ideal = dcg(sorted(qrels.values(), reverse=True)[:k])
    if ideal == 0:
        return None
    return dcg([qrels.get(e, 0) for e in ranked[:k]]) / ideal


def recall(ranked: Sequence[str], qrels: dict[str, int], k: int = K) -> float | None:
    relevant = {e for e, g in qrels.items() if g >= RELEVANT}
    if not relevant:
        return None
    return len(relevant & set(ranked[:k])) / len(relevant)


def reciprocal_rank(
    ranked: Sequence[str], qrels: dict[str, int], k: int = K
) -> float | None:
    if not any(g >= RELEVANT for g in qrels.values()):
        return None
    for place, edition in enumerate(ranked[:k], start=1):
        if qrels.get(edition, 0) >= RELEVANT:
            return 1.0 / place
    return 0.0


def judged(ranked: Sequence[str], qrels: dict[str, int], k: int = K) -> float | None:
    """The share of the top k that anyone graded. Unjudged titles count as
    0 in the other metrics, so a low share means the scores undersell the
    system: grade its unjudged titles (the pool command) before trusting it."""
    top = ranked[:k]
    if not top:
        return None
    return sum(e in qrels for e in top) / len(top)


def top_is_exact(ranked: Sequence[str], qrels: dict[str, int]) -> bool:
    return bool(ranked) and qrels.get(ranked[0], 0) == 3


def qrels_by_query(judgements: Iterable[dict]) -> dict[str, dict[str, int]]:
    """One grade per query and title. With several judges, the mean rounded
    down: the guidelines' "when in doubt, the lower grade"."""
    grades: dict[tuple[str, str], list[int]] = defaultdict(list)
    for j in judgements:
        grades[(j["query_id"], j["edition_id"])].append(j["grade"])
    qrels: dict[str, dict[str, int]] = defaultdict(dict)
    for (query_id, edition_id), values in grades.items():
        qrels[query_id][edition_id] = math.floor(sum(values) / len(values))
    return dict(qrels)


def mean(values: Iterable[float | None]) -> tuple[float | None, int]:
    present = [v for v in values if v is not None]
    return (sum(present) / len(present) if present else None), len(present)


def bootstrap_interval(
    differences: Sequence[float], samples: int = BOOTSTRAP_SAMPLES, seed: int = 10
) -> tuple[float, float] | None:
    """A 95% interval for the mean of paired differences, by resampling the
    queries with replacement. Seeded, so a report can be reproduced."""
    if len(differences) < 2:
        return None
    rng = random.Random(seed)
    n = len(differences)
    means = sorted(
        sum(differences[rng.randrange(n)] for _ in range(n)) / n for _ in range(samples)
    )
    return means[int(0.025 * samples)], means[int(0.975 * samples) - 1]


@dataclass
class Comparison:
    queries: int
    base: float
    other: float
    relative: float | None
    interval: tuple[float, float] | None
    wins: int
    losses: int
    ties: int


def compare(
    base: dict[str, float | None], other: dict[str, float | None]
) -> Comparison:
    """Paired, over the queries both systems have a score for."""
    shared = [q for q in base if base[q] is not None and other.get(q) is not None]
    diffs = [other[q] - base[q] for q in shared]
    b = sum(base[q] for q in shared) / len(shared) if shared else 0.0
    o = sum(other[q] for q in shared) / len(shared) if shared else 0.0
    return Comparison(
        queries=len(shared),
        base=b,
        other=o,
        relative=(o - b) / b if b else None,
        interval=bootstrap_interval(diffs),
        wins=sum(d > 1e-9 for d in diffs),
        losses=sum(d < -1e-9 for d in diffs),
        ties=sum(abs(d) <= 1e-9 for d in diffs),
    )


# --- embeddings ----------------------------------------------------------------------


def _pack(vector: Sequence[float]) -> str:
    return base64.b64encode(array("f", vector).tobytes()).decode("ascii")


def _unpack(text: str) -> list[float]:
    values = array("f")
    values.frombytes(base64.b64decode(text))
    return list(values)


class VectorStore:
    """Embeddings already paid for, by model, dimensions and text, so a
    second run costs nothing. Kept in work/, which git ignores."""

    def __init__(self, root: Path, model: str, dimensions: int) -> None:
        self.path = root / f"{model}-{dimensions}.json"
        self.model, self.dimensions = model, dimensions
        self.vectors: dict[str, str] = {}
        if self.path.exists():
            self.vectors = json.loads(self.path.read_text(encoding="utf-8"))

    @staticmethod
    def key(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, text: str) -> list[float] | None:
        packed = self.vectors.get(self.key(text))
        return _unpack(packed) if packed else None

    def put(self, text: str, vector: Sequence[float]) -> None:
        self.vectors[self.key(text)] = _pack(vector)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.vectors, sort_keys=True), encoding="utf-8")


def embed_all(
    texts: Iterable[str],
    store: VectorStore,
    provider,
    *,
    spend: bool,
    price_per_mtok_usd: float,
    batch: int = 64,
) -> dict[str, list[float]]:
    """Every text's vector: from the store, or from the provider. A paid
    provider is called only with spend=True, after saying what it costs."""
    unique = list(dict.fromkeys(texts))
    missing = [t for t in unique if store.get(t) is None]
    if missing:
        tokens = estimate_tokens(missing)
        cost = tokens * price_per_mtok_usd / 1_000_000
        paid = not isinstance(provider, MockEmbeddings)
        if provider is None:
            raise BenchmarkError(
                f"{len(missing)} texts have no {store.dimensions}-dimension "
                "embedding yet, and no OpenAI key is set"
            )
        if paid and not spend:
            raise BenchmarkError(
                f"{len(missing)} texts need {store.dimensions}-dimension embeddings: "
                f"about {tokens} tokens, USD {cost:.4f}. Run again with --spend "
                "to pay for them"
            )
        if paid:
            print(
                f"Embedding {len(missing)} texts at {store.dimensions} dimensions: "
                f"about {tokens} tokens, USD {cost:.4f}"
            )
        for start in range(0, len(missing), batch):
            chunk = missing[start : start + batch]
            result = provider.embed_documents(chunk)
            for text, vector in zip(chunk, result.vectors, strict=True):
                store.put(text, vector)
            if paid:
                store.save()  # keep what was paid for, even if a later batch fails
    return {t: store.get(t) for t in unique}


class StoredQueries:
    """A provider for Searcher.lookup that answers from vectors already
    fetched, so the guards decide exactly as in the API."""

    def __init__(self, model: str, dimensions: int, vectors: dict[str, list[float]]):
        self.model, self.dimensions, self.vectors = model, dimensions, vectors

    def embed_query(self, text: str) -> Embeddings:
        vector = self.vectors.get(text)
        if vector is None:
            raise EmbeddingError("unavailable")
        return Embeddings([vector], self.model, self.dimensions, 0, 0)

    def embed_documents(self, texts: Sequence[str]) -> Embeddings:
        raise EmbeddingError("unavailable")


# --- systems ----------------------------------------------------------------------


@dataclass
class Answer:
    ranked: list[str]
    outcome: str | None = None  # Searcher.lookup's outcome, for AI modes


@dataclass
class Catalogue:
    """What every system's run shares: each published title's summary and
    the text of its embedded document."""

    everything: list[search.Candidate]
    documents: dict[str, str]
    names: set[str]


def read_catalogue_for_run(conn) -> Catalogue:
    rows = conn.execute(
        f"""
        select {viewer._SUMMARY}, e.published_at, lower({search._TITLE})
        {viewer._FROM}
        where {viewer._SERVABLE}
        """,
        viewer._AGES,
    ).fetchall()
    n = viewer._SUMMARY_COLUMNS
    everything = [
        search.Candidate(
            summary=viewer.EditionSummary(*row[:n]),
            published_at=row[n],
            exact=None,
            contains=False,
            starts=False,
            sort_title=row[n + 1] or "",
            trigram=0.0,
            words=None,
            distance=None,
        )
        for row in rows
    ]
    documents = {str(t.edition_id): build_document(t) for t in read_catalogue(conn)}
    return Catalogue(everything, documents, search.read_names(conn))


def cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    return 1.0 - sum(x * y for x, y in zip(a, b, strict=True))


def with_distances(
    lexical: Sequence[search.Candidate],
    catalogue: Catalogue,
    query_vector: Sequence[float],
    document_vectors: dict[str, list[float]],
    min_similarity: float,
) -> list[search.Candidate]:
    """What search.read_candidates returns with a vector: the lexical
    candidates with their distance, and any other title near enough."""
    distances = {
        str(c.id): cosine_distance(query_vector, document_vectors[str(c.id)])
        for c in catalogue.everything
        if str(c.id) in document_vectors
    }
    found = [replace(c, distance=distances.get(str(c.id))) for c in lexical]
    seen = {c.id for c in lexical}
    found += [
        replace(c, distance=distances[str(c.id)])
        for c in catalogue.everything
        if c.id not in seen
        and str(c.id) in distances
        and distances[str(c.id)] <= 1.0 - min_similarity
    ]
    return found


@dataclass
class System:
    name: str
    mode: str  # "today", "lexical", "semantic" or "hybrid"
    dimensions: int | None = None
    min_similarity: float = MIN_SIMILARITY
    searcher: search.Searcher | None = None
    document_vectors: dict[str, list[float]] = field(default_factory=dict)


def answer(conn, system: System, query: str, catalogue: Catalogue) -> Answer:
    if system.mode == "today":
        found = viewer.list_editions(conn, limit=K, offset=0, query=query)
        return Answer([str(s.id) for s in found])
    lexical = search.read_candidates(conn, query)
    if system.mode == "lexical":
        ranked = search.rank(lexical, mode="lexical", has_vector=False)
        return Answer([str(c.id) for c in ranked[:K]])
    lookup = system.searcher.lookup(query)
    candidates = lexical
    if lookup.vector is not None:
        candidates = with_distances(
            lexical,
            catalogue,
            [float(x) for x in lookup.vector.vector],
            system.document_vectors,
            system.min_similarity,
        )
    ranked = search.rank(
        candidates,
        mode=system.mode,
        has_vector=lookup.vector is not None,
        min_similarity=system.min_similarity,
    )
    return Answer([str(c.id) for c in ranked[:K]], lookup.outcome)


def make_systems(
    catalogue: Catalogue,
    queries: Sequence[str],
    *,
    dimensions: Sequence[int],
    thresholds: Sequence[float],
    provider_for: Callable[[int], object],
    store_for: Callable[[int], VectorStore],
    spend: bool,
    price_per_mtok_usd: float,
    model: str,
) -> list[System]:
    systems = [System("today", "today"), System("lexical", "lexical")]
    query_texts = [normalise_query(q) for q in queries]
    for d in dimensions:
        provider, store = provider_for(d), store_for(d)
        vectors = embed_all(
            [*catalogue.documents.values(), *query_texts],
            store,
            provider,
            spend=spend,
            price_per_mtok_usd=price_per_mtok_usd,
        )
        documents = {e: vectors[text] for e, text in catalogue.documents.items()}
        stored = StoredQueries(model, d, {t: vectors[t] for t in query_texts})
        for threshold in thresholds:
            suffix = f"-{d}" + (f"@{threshold:g}" if len(thresholds) > 1 else "")
            for mode in ("semantic", "hybrid"):
                searcher = search.Searcher(
                    stored,
                    mode=mode,
                    min_length=MIN_LENGTH,
                    min_similarity=threshold,
                    names=lambda: catalogue.names,
                )
                systems.append(
                    System(mode + suffix, mode, d, threshold, searcher, documents)
                )
    return systems


# --- scoring and the report ----------------------------------------------------------


@dataclass
class Run:
    split: str
    queries: list[dict]  # ready and graded
    skipped: int  # ready but not graded yet
    qrels: dict[str, dict[str, int]]
    systems: list[str]
    answers: dict[str, dict[str, Answer]]  # system -> query id -> answer
    provider: str
    model: str
    catalogue_size: int
    min_similarity: Sequence[float]
    taken_at: str


def scores(run: Run, system: str, metric: Callable) -> dict[str, float | None]:
    return {
        q["id"]: metric(run.answers[system][q["id"]].ranked, run.qrels[q["id"]])
        for q in run.queries
    }


METRICS = {
    "nDCG@10": ndcg,
    "Recall@10": recall,
    "MRR@10": reciprocal_rank,
    "Judged@10": judged,
}


def _f(value: float | None, digits: int = 3) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def report(run: Run) -> str:
    lines = [
        f"# AI search benchmark: {run.split} set",
        "",
    ]
    if run.provider == "mock":
        lines += [
            "> **Mock embeddings.** The vectors are word hashes, not meaning. "
            "These figures test the pipeline only and say nothing about AI search.",
            "",
        ]
    lines += [
        f"- Run on {run.taken_at}, against {run.catalogue_size} published titles.",
        f"- {len(run.queries)} graded queries; {run.skipped} ready queries "
        "not graded yet were left out.",
        f"- Embeddings: {run.provider} `{run.model}`; minimum similarity "
        + ", ".join(f"{t:g}" for t in run.min_similarity)
        + f"; queries shorter than {MIN_LENGTH} letters or equal to a title or "
        "VJ's name are not embedded (Phase 5).",
        "- Grades 0–3, gain 2^grade − 1; relevant means grade 2 or more. "
        "Unjudged titles count as 0: see Judged@10.",
        "",
        "## All queries",
        "",
        "| System | " + " | ".join(METRICS) + " | nDCG vs today | 95% interval | "
        "better / worse / same |",
        "| --- |" + " ---: |" * len(METRICS) + " ---: | :---: | :---: |",
    ]
    base = scores(run, "today", ndcg)
    for system in run.systems:
        cells = []
        for metric in METRICS.values():
            value, n = mean(scores(run, system, metric).values())
            cells.append(f"{_f(value)} ({n})")
        if system == "today":
            versus = ["", "", ""]
        else:
            c = compare(base, scores(run, system, ndcg))
            rel = "–" if c.relative is None else f"{c.relative:+.1%}"
            ci = (
                "–"
                if c.interval is None
                else f"{c.interval[0]:+.3f} to {c.interval[1]:+.3f}"
            )
            versus = [rel, ci, f"{c.wins} / {c.losses} / {c.ties}"]
        lines.append(f"| {system} | " + " | ".join(cells + versus) + " |")
    lines += [
        "",
        "Figures in brackets are the number of queries behind each mean. "
        "The interval is for the difference in mean nDCG@10 against today, "
        "by bootstrap over queries.",
        "",
        "## nDCG@10 by query type",
        "",
        "| Type | Queries | " + " | ".join(run.systems) + " |",
        "| --- | ---: |" + " ---: |" * len(run.systems),
    ]
    types = list(dict.fromkeys(q["type"] for q in run.queries))
    for t in evaltool.TYPES:
        if t not in types:
            continue
        ids = [q["id"] for q in run.queries if q["type"] == t]
        cells = []
        n = 0
        for system in run.systems:
            values = scores(run, system, ndcg)
            value, n = mean(values[i] for i in ids)
            cells.append(_f(value))
        lines.append(f"| {t} | {n} | " + " | ".join(cells) + " |")

    lines += ["", "## Exact titles", ""]
    title_ids = [q["id"] for q in run.queries if q["type"] in TITLE_TYPES]
    if title_ids:
        lines += [
            "The right title first, for title queries "
            f"({', '.join(TITLE_TYPES)}): the audit's gate is no material "
            "regression against today.",
            "",
            "| System | Right title first | Lost against today |",
            "| --- | ---: | ---: |",
        ]
        first = {
            s: {
                i: top_is_exact(run.answers[s][i].ranked, run.qrels[i])
                for i in title_ids
            }
            for s in run.systems
        }
        for s in run.systems:
            lost = [i for i in title_ids if first["today"][i] and not first[s][i]]
            lines.append(
                f"| {s} | {sum(first[s].values())} of {len(title_ids)} | "
                + (", ".join(lost) if lost else "none")
                + " |"
            )
    else:
        lines.append("No title query is graded yet.")

    empty = [q["id"] for q in run.queries if not any(run.qrels[q["id"]].values())]
    lines += ["", "## Queries with no right answer", ""]
    if empty:
        lines += [
            "Every graded title is a 0, so nDCG can't be computed. Fewer "
            "results shown is better.",
            "",
            "| System | Mean results shown (of 10) |",
            "| --- | ---: |",
        ]
        for s in run.systems:
            shown = sum(len(run.answers[s][i].ranked) for i in empty) / len(empty)
            lines.append(f"| {s} | {shown:.1f} |")
    else:
        lines.append("None graded yet.")

    ai = [s for s in run.systems if s not in ("today", "lexical")]
    if ai:
        lines += ["", "## Which queries were embedded", ""]
        outcomes = defaultdict(int)
        for q in run.queries:
            outcomes[run.answers[ai[0]][q["id"]].outcome] += 1
        lines.append(
            ", ".join(f"{k}: {v}" for k, v in sorted(outcomes.items(), key=str))
            + " (the rest are answered lexically, as in the API)."
        )
    lines += ["", "## Release gate (audit, section 11)", ""]
    hybrids = [s for s in run.systems if s.startswith("hybrid")]
    for s in hybrids:
        c = compare(base, scores(run, s, ndcg))
        passed = c.relative is not None and c.relative >= GATE_RELATIVE_NDCG
        lines.append(
            f"- {s}: nDCG@10 {_f(c.other)} against today's {_f(c.base)} "
            f"({'–' if c.relative is None else f'{c.relative:+.1%}'}): "
            + ("meets" if passed else "does not meet")
            + " the +10% gate."
        )
    shares = {s: mean(scores(run, s, judged).values())[0] for s in run.systems}
    low = [s for s, share in shares.items() if share is not None and share < 0.9]
    if low:
        lines += [
            "",
            "**Caution:** under 90% of the top 10 is graded for "
            + ", ".join(low)
            + ". Their scores are too low by an unknown amount. Run the pool "
            "command and grade the new pairs before drawing conclusions.",
        ]
    return "\n".join(lines) + "\n"


def as_json(run: Run) -> dict:
    return {
        "split": run.split,
        "taken_at": run.taken_at,
        "provider": run.provider,
        "model": run.model,
        "catalogue_size": run.catalogue_size,
        "min_similarity": list(run.min_similarity),
        "systems": run.systems,
        "queries": [
            {
                "id": q["id"],
                "type": q["type"],
                "text": q["text"],
                "results": {
                    s: {
                        "ranked": run.answers[s][q["id"]].ranked,
                        "outcome": run.answers[s][q["id"]].outcome,
                        **{
                            name: metric(
                                run.answers[s][q["id"]].ranked, run.qrels[q["id"]]
                            )
                            for name, metric in METRICS.items()
                        },
                    }
                    for s in run.systems
                },
            }
            for q in run.queries
        ],
    }


# --- running ---------------------------------------------------------------------


def ready_queries(dataset: evaltool.Dataset, split: str) -> list[dict]:
    return [q for q in dataset.queries[split] if not evaltool.query_needs(q)]


def check_split(dataset: evaltool.Dataset, split: str, final: bool) -> None:
    if split == "heldout":
        if not final:
            raise BenchmarkError(
                "the held-out set is for the final verdict: pass --final, once "
                "every setting has been chosen on the tuning set"
            )
        if not dataset.manifest.get("heldout", {}).get("frozen"):
            raise BenchmarkError("freeze the held-out set first (evaltool.py freeze)")


def execute(
    db,
    dataset: evaltool.Dataset,
    split: str,
    *,
    queries: Sequence[dict] | None = None,
    graded_only: bool = True,
    dimensions: Sequence[int] = DIMENSIONS,
    thresholds: Sequence[float] = (MIN_SIMILARITY,),
    provider_for: Callable[[int], object],
    store_for: Callable[[int], VectorStore],
    spend: bool = False,
    price_per_mtok_usd: float = 0.02,
    model: str = MODEL,
    provider_name: str = "openai",
) -> Run:
    qrels = qrels_by_query(dataset.judgements)
    ready = list(queries) if queries is not None else ready_queries(dataset, split)
    chosen = [q for q in ready if q["id"] in qrels] if graded_only else ready
    with db.anonymous() as conn:
        catalogue = read_catalogue_for_run(conn)
    systems = make_systems(
        catalogue,
        [q["text"] for q in chosen],
        dimensions=dimensions,
        thresholds=thresholds,
        provider_for=provider_for,
        store_for=store_for,
        spend=spend,
        price_per_mtok_usd=price_per_mtok_usd,
        model=model,
    )
    answers: dict[str, dict[str, Answer]] = {s.name: {} for s in systems}
    with db.anonymous() as conn:
        for q in chosen:
            for s in systems:
                answers[s.name][q["id"]] = answer(conn, s, q["text"], catalogue)
    return Run(
        split=split,
        queries=chosen,
        skipped=len(ready) - len(chosen),
        qrels={q["id"]: qrels.get(q["id"], {}) for q in chosen},
        systems=[s.name for s in systems],
        answers=answers,
        provider=provider_name,
        model=model,
        catalogue_size=len(catalogue.everything),
        min_similarity=list(thresholds),
        taken_at=datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
    )


def unjudged_pairs(run: Run, judge: str, dataset: evaltool.Dataset) -> list[tuple]:
    """Every system's top 10 that this judge hasn't graded: pool deepening."""
    done = {
        (j["query_id"], j["edition_id"])
        for j in dataset.judgements
        if j["judge"] == judge
    }
    pairs = []
    for q in run.queries:
        seen: set[str] = set()
        for s in run.systems:
            for e in run.answers[s][q["id"]].ranked:
                if e not in seen and (q["id"], e) not in done:
                    seen.add(e)
                    pairs.append((q, e))
    return pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dataset", type=Path, default=evaltool.DEFAULT_DATASET)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "pool"):
        p = commands.add_parser(name)
        p.add_argument("--split", choices=evaltool.SPLITS, required=True)
        p.add_argument("--dimensions", type=int, nargs="+", default=list(DIMENSIONS))
        p.add_argument(
            "--min-similarity", type=float, nargs="+", default=[MIN_SIMILARITY]
        )
        p.add_argument("--provider", choices=("openai", "mock"), default="openai")
        p.add_argument("--spend", action="store_true", help="allow paid OpenAI calls")
        p.add_argument("--final", action="store_true")
    commands.choices["pool"].add_argument("--judge", required=True)
    commands.choices["run"].add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    evaltool.utf8_console()

    from app.config import Settings
    from app.db import Database

    report_ = evaltool.Report()
    dataset = evaltool.load(args.dataset, report_)
    evaltool.validate(dataset, report_)
    try:
        if report_.errors:
            raise BenchmarkError("the dataset isn't valid: run evaltool.py validate")
        check_split(dataset, args.split, args.final)
        graded = qrels_by_query(dataset.judgements)
        ready = ready_queries(dataset, args.split)
        if args.command == "run" and not any(q["id"] in graded for q in ready):
            raise BenchmarkError(
                f"no query in the {args.split} set is graded yet: grade some with "
                "evaltool.py sheet and import first. Nothing was embedded or paid for"
            )
        settings = Settings()
        key = settings.openai_api_key
        work = evaltool.WORK / "embeddings"

        def provider_for(d: int):
            if args.provider == "mock":
                return MockEmbeddings(model="mock-embedding", dimensions=d)
            if key is None:
                return None
            return OpenAIEmbeddings(
                key.get_secret_value(),
                model=MODEL,
                dimensions=d,
                query_timeout=10,
                index_timeout=60,
                max_retries=3,
                batch_size=64,
                meter=UsageCounter(settings.openai_price_per_mtok_usd),
            )

        model = "mock-embedding" if args.provider == "mock" else MODEL
        db = Database(evaltool.database_url())
        db.open()
        try:
            run = execute(
                db,
                dataset,
                args.split,
                graded_only=args.command == "run",
                dimensions=args.dimensions,
                thresholds=args.min_similarity,
                provider_for=provider_for,
                store_for=lambda d: VectorStore(work, model, d),
                spend=args.spend,
                price_per_mtok_usd=settings.openai_price_per_mtok_usd,
                model=model,
                provider_name=args.provider,
            )
            if args.command == "pool":
                pairs = unjudged_pairs(run, args.judge, dataset)
                _, synopses = evaltool.read_database(evaltool.database_url())
                rows = []
                for q, e in pairs:
                    entry = dataset.edition(e)
                    if entry is None:
                        raise BenchmarkError(
                            f"edition {e} isn't in the catalogue snapshot: run "
                            "evaltool.py snapshot first"
                        )
                    rows.append(
                        {
                            "query_id": q["id"],
                            "query": q["text"],
                            "intent": q["intent"],
                            "edition_id": e,
                            "title": entry["title"],
                            "vj": entry["vj"] or "",
                            "year": entry["year"] or "",
                            "genres": ", ".join(entry["genres"]),
                            "synopsis": synopses.get(e, ""),
                            "grade": "",
                            "note": "",
                        }
                    )
                rows.sort(key=lambda r: (r["query_id"], evaltool.normalise(r["title"])))
                out = evaltool.WORK / f"{args.split}-{args.judge}-pool.csv"
                evaltool.write_sheet(out, rows)
                print(f"{len(rows)} unjudged pairs from the systems' top {K} in {out}")
                return 0
        finally:
            db.close()
        text = report(run)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
        out = args.out or evaltool.WORK / f"results-{args.split}-{stamp}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        out.with_suffix(".json").write_text(
            json.dumps(as_json(run), indent=1, ensure_ascii=False), encoding="utf-8"
        )
        print(text)
        print(f"Written to {out} and {out.with_suffix('.json').name}")
    except (BenchmarkError, evaltool.DatasetError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
