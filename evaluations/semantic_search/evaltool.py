"""The AI search evaluation dataset: checks it, and helps people label it.

AI search Phase 9. See docs/ai-search/09-evaluation-dataset.md and the
GUIDELINES.md beside this file. Run from the repository root with the API's
virtual environment (only the standard library is needed, except psycopg for
the two commands that read a database):

    python evaluations/semantic_search/evaltool.py validate
    python evaluations/semantic_search/evaltool.py stats
    python evaluations/semantic_search/evaltool.py find "evil dead"
    python evaluations/semantic_search/evaltool.py sheet --split tuning --judge owner
    python evaluations/semantic_search/evaltool.py import \
        evaluations/semantic_search/work/tuning-owner.csv --judge owner
    python evaluations/semantic_search/evaltool.py snapshot
    python evaluations/semantic_search/evaltool.py freeze

`sheet` and `snapshot` read the catalogue from VELORAUG_EVAL_DATABASE_URL,
which should be the veloraug_app connection of the database the snapshot was
taken from. That role sees published editions only, and both commands only
read. The sheet holds synopses, so it is written to work/, which git ignores.

Nothing here judges relevance. Grades come only from people, through
`import`, and a judge's name that looks like a machine is refused.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import json
import math
import os
import re
import sys
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DATASET = HERE / "dataset" / "v1"
WORK = HERE / "work"

SPLITS = ("tuning", "heldout")
TYPES = (
    "exact_title",
    "partial_title",
    "misspelt_title",
    "punctuation_title",
    "vj",
    "title_and_vj",
    "genre_category",
    "descriptive",
    "character_person",
    "no_answer",
    "luganda",
    "mixed_language",
)
LANGUAGES = ("en", "lg", "mixed")
ORIGINS = ("drafted", "owner", "reviewer", "viewer")
GRADES = (0, 1, 2, 3)
QUERY_FIELDS = (
    "id",
    "text",
    "type",
    "language",
    "intent",
    "origin",
    "approved_by",
    "reviewed_by",
)
JUDGEMENT_FIELDS = ("query_id", "edition_id", "grade", "judge", "judged_on")
CATALOGUE_FIELDS = (
    "edition_id",
    "kind",
    "title",
    "source_title",
    "vj",
    "year",
    "genres",
    "categories",
)

QUERY_ID = re.compile(r"^q\d{3,4}$")
NAME = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
# A grade is a person's judgement. These names say it isn't.
MACHINE_WORDS = (
    "ai",
    "auto",
    "bot",
    "claude",
    "draft",
    "gpt",
    "llm",
    "machine",
    "model",
    "openai",
    "script",
)


# --- reading ---------------------------------------------------------------


class DatasetError(Exception):
    pass


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def read_jsonl(path: Path, report: Report) -> list[dict]:
    rows = []
    if not path.exists():
        report.error(f"{path.name}: missing")
        return rows
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                report.error(f"{path.name}:{number}: not JSON ({e.msg})")
                continue
            if not isinstance(row, dict):
                report.error(f"{path.name}:{number}: not a JSON object")
                continue
            row["_where"] = f"{path.name}:{number}"
            rows.append(row)
    return rows


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            clean = {k: v for k, v in row.items() if not k.startswith("_")}
            f.write(json.dumps(clean, ensure_ascii=False) + "\n")


@dataclass
class Dataset:
    root: Path
    manifest: dict
    queries: dict[str, list[dict]]
    judgements: list[dict]
    catalogue: list[dict]

    def all_queries(self) -> list[dict]:
        return [q for split in SPLITS for q in self.queries[split]]

    def query(self, query_id: str) -> dict | None:
        return next((q for q in self.all_queries() if q.get("id") == query_id), None)

    def edition(self, edition_id: str) -> dict | None:
        return next(
            (e for e in self.catalogue if e.get("edition_id") == edition_id), None
        )


def load(root: Path, report: Report | None = None) -> Dataset:
    report = report if report is not None else Report()
    manifest_path = root / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        report.error(f"manifest.json: cannot be read ({e})")
        manifest = {}
    queries = {
        split: read_jsonl(root / f"queries-{split}.jsonl", report) for split in SPLITS
    }
    for split, rows in queries.items():
        for row in rows:
            row["_split"] = split
    return Dataset(
        root=root,
        manifest=manifest,
        queries=queries,
        judgements=read_jsonl(root / "judgements.jsonl", report),
        catalogue=read_jsonl(root / "catalogue.jsonl", report),
    )


# --- rules -----------------------------------------------------------------


def normalise(text: str) -> str:
    """Lower case, apostrophes dropped, other punctuation as spaces."""
    text = re.sub(r"['’`]", "", text.lower())
    return " ".join(re.findall(r"[^\W_]+", text))


def is_machine_name(name: str) -> bool:
    return any(part in MACHINE_WORDS for part in name.split("-"))


def person_name_problem(value: object) -> str | None:
    if not isinstance(value, str) or not NAME.match(value):
        return "must be a short role name in lower case, such as owner or lg-reviewer-1"
    if is_machine_name(value):
        return "names a machine; only a person can approve, review or judge"
    return None


def heldout_digest(rows: list[dict]) -> str:
    """Of the held-out queries' content, so line endings and key order don't
    matter but any change to a query does."""
    canonical = "\n".join(
        json.dumps(
            {k: v for k, v in row.items() if not k.startswith("_")},
            sort_keys=True,
            ensure_ascii=False,
        )
        for row in sorted(rows, key=lambda r: str(r.get("id")))
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def query_needs(query: dict) -> list[str]:
    """What a query still lacks before a benchmark may use it (judgements
    aside)."""
    needs = []
    if query.get("text") is None:
        needs.append("text")
        return needs
    if query.get("origin") == "drafted" and not query.get("approved_by"):
        needs.append("approval")
    if query.get("language") in ("lg", "mixed") and not query.get("reviewed_by"):
        needs.append("Luganda review")
    return needs


def validate(dataset: Dataset, report: Report | None = None) -> Report:
    report = report if report is not None else Report()
    _check_manifest(dataset, report)
    edition_ids = _check_catalogue(dataset, report)
    query_ids = _check_queries(dataset, report)
    _check_judgements(dataset, report, query_ids, edition_ids)
    return report


def _check_manifest(dataset: Dataset, report: Report) -> None:
    m = dataset.manifest
    if m.get("version") != dataset.root.name:
        report.error(
            f"manifest.json: version {m.get('version')!r} isn't the folder's name "
            f"{dataset.root.name!r}"
        )
    catalogue = m.get("catalogue") or {}
    try:
        date.fromisoformat(str(catalogue.get("taken_on")))
    except ValueError:
        report.error("manifest.json: catalogue.taken_on must be a date")
    present = [e for e in dataset.catalogue if not e.get("removed")]
    if catalogue.get("editions") != len(present):
        report.error(
            f"manifest.json: catalogue.editions is {catalogue.get('editions')}, "
            f"but catalogue.jsonl has {len(present)} editions"
        )
    heldout = m.get("heldout") or {}
    if heldout.get("frozen") is True:
        digest = heldout_digest(dataset.queries["heldout"])
        if heldout.get("sha256") != digest:
            report.error(
                "queries-heldout.jsonl changed after it was frozen. A held-out "
                "set is only fair if nobody changes it after seeing results; "
                "make a new dataset version instead"
            )
    elif heldout.get("frozen") is not False:
        report.error("manifest.json: heldout.frozen must be true or false")


def _check_catalogue(dataset: Dataset, report: Report) -> set[str]:
    seen: set[str] = set()
    for e in dataset.catalogue:
        where = e["_where"]
        missing = [f for f in CATALOGUE_FIELDS if f not in e]
        if missing:
            report.error(f"{where}: missing {', '.join(missing)}")
            continue
        try:
            canonical = str(uuid.UUID(str(e["edition_id"])))
        except ValueError:
            report.error(f"{where}: edition_id isn't a UUID")
            continue
        if canonical != e["edition_id"]:
            report.error(f"{where}: edition_id must be a lower-case UUID")
        if canonical in seen:
            report.error(f"{where}: edition {canonical} is listed twice")
        seen.add(canonical)
        if e["kind"] not in ("movie", "series"):
            report.error(f"{where}: kind must be movie or series")
        if not isinstance(e["title"], str) or not e["title"].strip():
            report.error(f"{where}: title is empty")
        for f in ("genres", "categories"):
            if not isinstance(e[f], list) or not all(isinstance(x, str) for x in e[f]):
                report.error(f"{where}: {f} must be a list of words")
    return seen


def _check_queries(dataset: Dataset, report: Report) -> set[str]:
    ids: set[str] = set()
    texts: dict[str, str] = {}
    types_by_split: dict[str, Counter] = {s: Counter() for s in SPLITS}
    for q in dataset.all_queries():
        where = q["_where"]
        missing = [f for f in QUERY_FIELDS if f not in q]
        if missing:
            report.error(f"{where}: missing {', '.join(missing)}")
            continue
        unknown = [k for k in q if not k.startswith("_") and k not in QUERY_FIELDS]
        if unknown:
            report.error(f"{where}: unknown field {', '.join(unknown)}")
        qid = q["id"]
        if not isinstance(qid, str) or not QUERY_ID.match(qid):
            report.error(f"{where}: id must look like q001")
        elif qid in ids:
            report.error(f"{where}: id {qid} is used twice")
        ids.add(str(qid))
        if q["type"] not in TYPES:
            report.error(f"{where}: type {q['type']!r} isn't one of {', '.join(TYPES)}")
        if q["language"] not in LANGUAGES:
            report.error(f"{where}: language must be one of {', '.join(LANGUAGES)}")
        if q["type"] == "luganda" and q["language"] != "lg":
            report.error(f"{where}: a luganda query's language is lg")
        if q["type"] == "mixed_language" and q["language"] != "mixed":
            report.error(f"{where}: a mixed_language query's language is mixed")
        if not isinstance(q["intent"], str) or not q["intent"].strip():
            report.error(f"{where}: intent is empty; it tells judges what was meant")
        types_by_split[q["_split"]][q["type"]] += 1

        text = q["text"]
        if text is None:
            if q["origin"] is not None:
                report.error(f"{where}: a query without text has no origin yet")
            if q["language"] == "en":
                report.error(
                    f"{where}: only Luganda or mixed queries may wait for text"
                )
        else:
            if not isinstance(text, str) or not text.strip():
                report.error(f"{where}: text is empty; use null while it waits")
                continue
            if len(text) > 200:
                report.error(f"{where}: text is longer than search accepts (200)")
            if q["origin"] not in ORIGINS:
                report.error(f"{where}: origin must be one of {', '.join(ORIGINS)}")
            key = normalise(text)
            if key in texts:
                report.error(
                    f"{where}: the same query as {texts[key]}. A query in both "
                    "sets would leak the held-out set into tuning"
                )
            texts[key] = qid
        for f in ("approved_by", "reviewed_by"):
            if q[f] is not None:
                problem = person_name_problem(q[f])
                if problem:
                    report.error(f"{where}: {f} {problem}")
        if q["reviewed_by"] is not None and q["language"] == "en":
            report.warn(f"{where}: reviewed_by is for Luganda and mixed queries")
    for t in TYPES:
        total = sum(types_by_split[s][t] for s in SPLITS)
        for s in SPLITS:
            if total >= 2 and types_by_split[s][t] == 0:
                report.warn(f"type {t} has no queries in the {s} set")
    return ids


def _check_judgements(
    dataset: Dataset, report: Report, query_ids: set[str], edition_ids: set[str]
) -> None:
    seen: set[tuple] = set()
    for j in dataset.judgements:
        where = j.get("_where", f"new judgement {j.get('query_id')}")
        missing = [f for f in JUDGEMENT_FIELDS if f not in j]
        unknown = [
            k
            for k in j
            if not k.startswith("_") and k not in (*JUDGEMENT_FIELDS, "note")
        ]
        if missing or unknown:
            report.error(
                f"{where}: fields must be {', '.join(JUDGEMENT_FIELDS)} and note"
            )
            continue
        if j["query_id"] not in query_ids:
            report.error(f"{where}: no query {j['query_id']}")
        else:
            query = dataset.query(j["query_id"])
            if query is not None and query.get("text") is None:
                report.error(f"{where}: {j['query_id']} has no text to judge yet")
        if j["edition_id"] not in edition_ids:
            report.error(f"{where}: edition {j['edition_id']} isn't in catalogue.jsonl")
        if type(j["grade"]) is not int or j["grade"] not in GRADES:
            report.error(f"{where}: grade must be 0, 1, 2 or 3")
        problem = person_name_problem(j["judge"])
        if problem:
            report.error(f"{where}: judge {problem}")
        try:
            date.fromisoformat(str(j["judged_on"]))
        except ValueError:
            report.error(f"{where}: judged_on must be a date such as 2026-12-11")
        key = (j["query_id"], j["edition_id"], j["judge"])
        if key in seen:
            report.error(f"{where}: {j['judge']} judged this pair twice")
        seen.add(key)


# --- statistics --------------------------------------------------------------


def stats(dataset: Dataset) -> str:
    judged: dict[str, set[str]] = defaultdict(set)
    for j in dataset.judgements:
        judged[j["query_id"]].add(j["edition_id"])
    lines = [
        f"Dataset {dataset.root.name}: catalogue of "
        f"{dataset.manifest.get('catalogue', {}).get('editions')} editions, taken on "
        f"{dataset.manifest.get('catalogue', {}).get('taken_on')}; held-out "
        + (
            "frozen"
            if dataset.manifest.get("heldout", {}).get("frozen")
            else "not frozen"
        ),
        "",
        f"{'type':<18}{'tuning':>8}{'heldout':>9}{'ready':>7}{'judged':>8}",
    ]
    for t in TYPES:
        rows = [q for q in dataset.all_queries() if q.get("type") == t]
        if not rows:
            continue
        lines.append(
            f"{t:<18}"
            f"{sum(q['_split'] == 'tuning' for q in rows):>8}"
            f"{sum(q['_split'] == 'heldout' for q in rows):>9}"
            f"{sum(not query_needs(q) for q in rows):>7}"
            f"{sum(q['id'] in judged for q in rows):>8}"
        )
    everything = dataset.all_queries()
    lines.append(
        f"{'all':<18}{len(dataset.queries['tuning']):>8}"
        f"{len(dataset.queries['heldout']):>9}"
        f"{sum(not query_needs(q) for q in everything):>7}"
        f"{sum(q['id'] in judged for q in everything):>8}"
    )
    needs = Counter(n for q in everything for n in query_needs(q))
    lines += [
        "",
        "Still needed: "
        + (", ".join(f"{n} ({c})" for n, c in needs.items()) or "nothing"),
    ]
    judges = Counter(j["judge"] for j in dataset.judgements)
    lines.append(
        f"Judgements: {len(dataset.judgements)}"
        + (
            " by " + ", ".join(f"{k} ({v})" for k, v in sorted(judges.items()))
            if judges
            else ""
        )
    )
    grades = Counter(j["grade"] for j in dataset.judgements)
    if grades:
        lines.append("Grades: " + ", ".join(f"{g}: {grades[g]}" for g in GRADES))
    lines += agreement_lines(dataset.judgements)
    return "\n".join(lines)


def agreement_lines(judgements: list[dict]) -> list[str]:
    """How often two people gave a pair the same grade, and how often they
    were at most one grade apart."""
    by_pair: dict[tuple, list[int]] = defaultdict(list)
    for j in judgements:
        by_pair[(j["query_id"], j["edition_id"])].append(j["grade"])
    pairs = [
        (a, b)
        for grades in by_pair.values()
        if len(grades) > 1
        for i, a in enumerate(grades)
        for b in grades[i + 1 :]
    ]
    if not pairs:
        return ["Agreement: no pair has two judges yet"]
    same = sum(a == b for a, b in pairs) / len(pairs)
    close = sum(abs(a - b) <= 1 for a, b in pairs) / len(pairs)
    return [
        f"Agreement over {len(pairs)} doubly judged pairs: "
        f"{same:.0%} the same grade, {close:.0%} within one grade"
    ]


# --- pooling and sheets -------------------------------------------------------

STOPWORDS = frozenset(
    "a an and about are at be by film films for from i in is it movie movies "
    "of on or show something that the to vj want watch with".split()
)
POOL_DEPTH = 15
FUZZY_DEPTH = 5
FUZZY_MIN = 0.75


def words(text: str | None) -> list[str]:
    return [w for w in normalise(text or "").split() if w not in STOPWORDS]


def base_title(entry: dict) -> str:
    """The film's name without a part or episode number, so a pool that holds
    one VJ's edition or part also holds the others."""
    name = normalise(entry.get("source_title") or entry.get("title") or "")
    return re.sub(r"\s+(?:\d+(?:\s+\d+)?|e\d+|part\s+\d+)$", "", name)


def _document(entry: dict, synopsis: str | None) -> list[str]:
    titles = f"{entry.get('title')} {entry.get('source_title') or ''}"
    return (
        words(titles) * 2
        + words(entry.get("vj"))
        + words(" ".join(entry.get("genres") or []))
        + words(" ".join(entry.get("categories") or []))
        + (["series"] if entry.get("kind") == "series" else [])
        + words(synopsis)
    )


def bm25_scores(
    query: list[str], docs: list[list[str]], k1: float = 1.2, b: float = 0.75
) -> list[float]:
    n = len(docs)
    average = sum(len(d) for d in docs) / n if n else 0
    frequency = Counter(w for d in docs for w in set(d))
    scores = []
    for d in docs:
        counts = Counter(d)
        score = 0.0
        for w in set(query):
            if not counts[w]:
                continue
            idf = math.log(1 + (n - frequency[w] + 0.5) / (frequency[w] + 0.5))
            tf = counts[w]
            score += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len(d) / average))
        scores.append(score)
    return scores


def title_similarity(query: str, entry: dict) -> float:
    """Spelling closeness to a title, also against the title's start, so a
    misspelt "captian america" finds "Captain America Brave New World"."""
    q = normalise(query)
    best = 0.0
    for name in (entry.get("title"), entry.get("source_title")):
        n = normalise(name or "")
        if not n or not q:
            continue
        best = max(
            best,
            difflib.SequenceMatcher(None, q, n).ratio(),
            difflib.SequenceMatcher(None, q, n[: len(q)]).ratio(),
        )
    return best


def pool(
    query: dict, catalogue: list[dict], synopses: dict[str, str] | None = None
) -> list[dict]:
    """The editions a judge is shown for one query.

    Judging all 210 editions for 150 queries would take weeks, so judges see a
    pool: a word-match ranking over titles, VJs, genres, categories and (with
    a database) synopses; the titles closest in spelling; every edition or
    part of the same film as the top word matches and those; and, for a VJ
    query, all of that VJ's editions.
    Judges add anything relevant the pool missed. Phase 10 adds what each
    system under test ranks highly and is not judged yet.
    """
    synopses = synopses or {}
    current = [e for e in catalogue if not e.get("removed")]
    text = query.get("text") or ""
    terms = words(text)
    scores = bm25_scores(
        terms, [_document(e, synopses.get(e["edition_id"])) for e in current]
    )
    ranked = sorted(
        (i for i, s in enumerate(scores) if s > 0), key=lambda i: (-scores[i], i)
    )
    chosen = [current[i] for i in ranked[:POOL_DEPTH]]
    close = [
        e
        for e in sorted(current, key=lambda e: -title_similarity(text, e))[:FUZZY_DEPTH]
        if title_similarity(text, e) >= FUZZY_MIN
    ]
    films = {base_title(e) for e in chosen[:3] + close}
    chosen += close + [e for e in current if base_title(e) in films]
    if query.get("type") == "vj":
        chosen += [e for e in current if set(terms) & set(words(e.get("vj")))]
    unique = {e["edition_id"]: e for e in chosen}
    return sorted(unique.values(), key=lambda e: (normalise(e["title"]), e["vj"] or ""))


SHEET_COLUMNS = (
    "query_id",
    "query",
    "intent",
    "edition_id",
    "title",
    "vj",
    "year",
    "genres",
    "synopsis",
    "grade",
    "note",
)


def sheet_rows(
    dataset: Dataset,
    split: str,
    judge: str | None,
    synopses: dict[str, str] | None = None,
) -> list[dict]:
    done = {
        (j["query_id"], j["edition_id"])
        for j in dataset.judgements
        if j["judge"] == judge
    }
    rows = []
    for q in dataset.queries[split]:
        if q.get("text") is None:
            continue
        for e in pool(q, dataset.catalogue, synopses):
            if (q["id"], e["edition_id"]) in done:
                continue
            rows.append(
                {
                    "query_id": q["id"],
                    "query": q["text"],
                    "intent": q["intent"],
                    "edition_id": e["edition_id"],
                    "title": e["title"],
                    "vj": e["vj"] or "",
                    "year": e["year"] or "",
                    "genres": ", ".join(e["genres"]),
                    "synopsis": (synopses or {}).get(e["edition_id"], ""),
                    "grade": "",
                    "note": "",
                }
            )
    return rows


def write_sheet(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so Excel shows Luganda and other scripts correctly.
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def import_sheet(
    dataset: Dataset, path: Path, judge: str, judged_on: str, replace: bool = False
) -> int:
    """Adds the graded rows of a sheet to judgements.jsonl. Rows with no grade
    are skipped: unjudged is not the same as not relevant."""
    problem = person_name_problem(judge)
    if problem:
        raise DatasetError(f"judge {problem}")
    date.fromisoformat(judged_on)
    with open(path, encoding="utf-8-sig", newline="") as f:
        sheet = list(csv.DictReader(f))
    new: dict[tuple, dict] = {}
    for number, row in enumerate(sheet, start=2):
        grade = (row.get("grade") or "").strip()
        if not grade:
            continue
        if grade not in {str(g) for g in GRADES}:
            raise DatasetError(f"{path.name} row {number}: grade must be 0, 1, 2 or 3")
        query_id = (row.get("query_id") or "").strip()
        edition_id = (row.get("edition_id") or "").strip().lower()
        if dataset.query(query_id) is None:
            raise DatasetError(f"{path.name} row {number}: no query {query_id!r}")
        if dataset.edition(edition_id) is None:
            raise DatasetError(
                f"{path.name} row {number}: edition {edition_id!r} isn't in the "
                "catalogue; use the find command to look up an edition's id"
            )
        judgement = {
            "query_id": query_id,
            "edition_id": edition_id,
            "grade": int(grade),
            "judge": judge,
            "judged_on": judged_on,
        }
        note = (row.get("note") or "").strip()
        if note:
            judgement["note"] = note
        new[(query_id, edition_id, judge)] = judgement
    kept = []
    for j in dataset.judgements:
        key = (j["query_id"], j["edition_id"], j["judge"])
        if key in new and not replace:
            raise DatasetError(
                f"{judge} already judged {key[0]} / {key[1]}; use --replace to "
                "change earlier grades"
            )
        if key not in new:
            kept.append(j)
    merged = sorted(
        [*kept, *new.values()],
        key=lambda j: (j["query_id"], j["edition_id"], j["judge"]),
    )
    trial = Dataset(
        dataset.root, dataset.manifest, dataset.queries, merged, dataset.catalogue
    )
    report = validate(trial)
    if report.errors:
        raise DatasetError("not imported:\n  " + "\n  ".join(report.errors))
    write_jsonl(dataset.root / "judgements.jsonl", merged)
    return len(new)


def find(dataset: Dataset, text: str) -> list[dict]:
    terms = set(words(text))
    hits = [
        e
        for e in dataset.catalogue
        if terms
        and terms <= set(words(f"{e['title']} {e.get('source_title') or ''} {e['vj']}"))
    ]
    return sorted(hits, key=lambda e: (normalise(e["title"]), e["vj"] or ""))


def freeze(dataset: Dataset) -> str:
    waiting = [q["id"] for q in dataset.queries["heldout"] if query_needs(q)]
    if waiting:
        raise DatasetError(
            "held-out queries still need text, approval or review: "
            + ", ".join(waiting)
        )
    digest = heldout_digest(dataset.queries["heldout"])
    manifest = dict(dataset.manifest)
    manifest["heldout"] = {"frozen": True, "sha256": digest}
    (dataset.root / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return digest


# --- database ----------------------------------------------------------------

_SNAPSHOT_SQL = """
    select e.id::text, e.kind,
           coalesce(e.display_title, s.title),
           nullif(s.title, coalesce(e.display_title, s.title)),
           v.name, extract(year from s.release_date)::int,
           coalesce(s.genres, '{}'),
           array(select c.name from public.edition_categories ec
                 join public.categories c on c.id = ec.category_id
                 where ec.edition_id = e.id order by lower(c.name)),
           coalesce(e.overview, s.overview)
    from public.editions e
    join public.sources s on s.id = e.source_id
    left join public.vjs v on v.id = e.vj_id
    where e.status = 'published' and not e.test and e.deleted_at is null
    order by e.id
"""


def read_database(url: str) -> tuple[list[dict], dict[str, str]]:
    import psycopg  # only these commands need it

    with psycopg.connect(url) as conn:
        conn.read_only = True
        rows = conn.execute(_SNAPSHOT_SQL).fetchall()
    catalogue, synopses = [], {}
    for r in rows:
        catalogue.append(
            {
                "edition_id": r[0],
                "kind": r[1],
                "title": r[2],
                "source_title": r[3],
                "vj": r[4],
                "year": r[5],
                "genres": list(r[6]),
                "categories": list(r[7]),
            }
        )
        if r[8]:
            synopses[r[0]] = r[8]
    return catalogue, synopses


def merge_snapshot(old: list[dict], new: list[dict]) -> list[dict]:
    """Editions gone from the database stay, marked removed, so judgements
    that name them still make sense."""
    fresh = {e["edition_id"]: e for e in new}
    merged = list(fresh.values())
    for e in old:
        if e["edition_id"] not in fresh:
            merged.append(
                {
                    **{k: v for k, v in e.items() if not k.startswith("_")},
                    "removed": True,
                }
            )
    return sorted(merged, key=lambda e: e["edition_id"])


def check_same_catalogue(dataset: Dataset, found: list[dict]) -> None:
    """A sheet made from the wrong database (development has a handful of
    titles) would show most titles without their synopsis."""
    snapshot = {e["edition_id"] for e in dataset.catalogue if not e.get("removed")}
    shared = snapshot & {e["edition_id"] for e in found}
    if len(shared) < 0.9 * len(snapshot):
        raise DatasetError(
            f"this database has only {len(shared)} of the snapshot's "
            f"{len(snapshot)} titles. Use production's veloraug_app connection, "
            "the database the snapshot was taken from"
        )


def database_url() -> str:
    url = os.environ.get("VELORAUG_EVAL_DATABASE_URL")
    if not url:
        raise DatasetError(
            "set VELORAUG_EVAL_DATABASE_URL to the veloraug_app connection of "
            "the database the catalogue snapshot comes from"
        )
    return url


# --- command line --------------------------------------------------------------


def utf8_console() -> None:
    """Windows consoles default to a code page without "−" or Luganda's
    letters; titles and reports must print anyway."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass  # not a real console, such as a test's captured output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="check every rule; exit 1 on an error")
    commands.add_parser("stats", help="counts, what is still needed, agreement")
    p = commands.add_parser("find", help="look up editions by title or VJ words")
    p.add_argument("text")
    p = commands.add_parser("sheet", help="write a CSV of pooled pairs to grade")
    p.add_argument("--split", choices=SPLITS, required=True)
    p.add_argument("--judge", required=True)
    p.add_argument("--no-database", action="store_true", help="pool without synopses")
    p.add_argument("--out", type=Path)
    p = commands.add_parser("import", help="add a graded sheet's grades")
    p.add_argument("sheet", type=Path)
    p.add_argument("--judge", required=True)
    p.add_argument("--date", default=date.today().isoformat())
    p.add_argument("--replace", action="store_true")
    commands.add_parser("snapshot", help="refresh catalogue.jsonl from the database")
    commands.add_parser("freeze", help="fix the held-out set; later changes fail")
    args = parser.parse_args(argv)
    utf8_console()

    report = Report()
    dataset = load(args.dataset, report)
    try:
        if args.command == "validate":
            validate(dataset, report)
            for w in report.warnings:
                print(f"warning: {w}")
            for e in report.errors:
                print(f"error: {e}")
            print(
                f"{len(dataset.all_queries())} queries, {len(dataset.judgements)} "
                f"judgements, {len(dataset.catalogue)} editions: "
                + (f"{len(report.errors)} errors" if report.errors else "valid")
            )
            return 1 if report.errors else 0
        if report.errors:
            raise DatasetError(
                "the dataset can't be read:\n  " + "\n  ".join(report.errors)
            )
        if args.command == "stats":
            print(stats(dataset))
        elif args.command == "find":
            for e in find(dataset, args.text):
                print(f"{e['edition_id']}  {e['title']}  ({e['vj']}, {e['year']})")
        elif args.command == "sheet":
            problem = person_name_problem(args.judge)
            if problem:
                raise DatasetError(f"judge {problem}")
            synopses = {}
            if not args.no_database:
                found, synopses = read_database(database_url())
                check_same_catalogue(dataset, found)
            rows = sheet_rows(dataset, args.split, args.judge, synopses)
            out = args.out or WORK / f"{args.split}-{args.judge}.csv"
            write_sheet(out, rows)
            print(f"{len(rows)} pairs to grade in {out}")
        elif args.command == "import":
            count = import_sheet(
                dataset, args.sheet, args.judge, args.date, args.replace
            )
            print(f"{count} grades from {args.judge} added to judgements.jsonl")
        elif args.command == "snapshot":
            catalogue, _ = read_database(database_url())
            merged = merge_snapshot(dataset.catalogue, catalogue)
            write_jsonl(dataset.root / "catalogue.jsonl", merged)
            manifest = dict(dataset.manifest)
            manifest["catalogue"] = {
                **manifest.get("catalogue", {}),
                "taken_on": date.today().isoformat(),
                "editions": len(catalogue),
            }
            (dataset.root / "manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            print(f"catalogue.jsonl: {len(catalogue)} editions")
        elif args.command == "freeze":
            print(f"held-out set frozen: {freeze(dataset)}")
    except DatasetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
