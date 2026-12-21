"""AI search Phase 9: the evaluation dataset and its tool.

The tool lives in evaluations/semantic_search/ and uses only the standard
library, so these tests need no database.
"""

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "evaluations" / "semantic_search" / "evaltool.py"
DATASET = ROOT / "evaluations" / "semantic_search" / "dataset" / "v1"

_spec = importlib.util.spec_from_file_location("evaltool", TOOL)
evaltool = importlib.util.module_from_spec(_spec)
sys.modules["evaltool"] = evaltool
_spec.loader.exec_module(evaltool)

DUNKIRK = "6efd514b-866d-4fc3-827d-2796aa6c4e5b"


@pytest.fixture
def copy(tmp_path):
    """A writable copy of dataset v1."""
    target = tmp_path / "v1"
    shutil.copytree(DATASET, target)
    return target


def errors(root):
    return evaltool.validate(evaltool.load(root)).errors


def rewrite(path, change):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in change(rows)),
        encoding="utf-8",
    )


def make_placeholder(root, query_id="q130"):
    """Empties a Luganda query, as if it still waited for its text."""

    def empty(rows):
        for r in rows:
            if r["id"] == query_id:
                r["text"] = None
                r["origin"] = None
        return rows

    rewrite(root / "queries-tuning.jsonl", empty)


def judgement(**fields):
    base = {
        "query_id": "q001",
        "edition_id": DUNKIRK,
        "grade": 3,
        "judge": "owner",
        "judged_on": "2026-12-11",
    }
    return {**base, **fields}


def add_judgements(root, *rows):
    with open(root / "judgements.jsonl", "a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


# --- the committed dataset ---


def test_the_committed_dataset_is_valid():
    report = evaltool.validate(evaltool.load(DATASET))
    assert report.errors == []


def test_dunkirk_is_the_edition_the_tests_use():
    dataset = evaltool.load(DATASET)
    assert dataset.edition(DUNKIRK)["title"] == "Dunkirk"
    assert dataset.query("q001")["text"] == "dunkirk"


def test_every_type_is_in_both_sets():
    dataset = evaltool.load(DATASET)
    for split in evaltool.SPLITS:
        assert {q["type"] for q in dataset.queries[split]} == set(evaltool.TYPES)


def test_every_query_is_approved_by_the_owner():
    dataset = evaltool.load(DATASET)
    assert all(q["approved_by"] == "owner" for q in dataset.all_queries())
    assert all(evaltool.query_needs(q) == [] for q in dataset.all_queries())


def test_no_grade_was_written_by_the_tool_or_its_author():
    # Phase 9 ships queries only. Grades come from people, later.
    assert evaltool.load(DATASET).judgements == []


def test_the_drafted_luganda_queries_were_reviewed_by_the_owner():
    dataset = evaltool.load(DATASET)
    luganda = [q for q in dataset.all_queries() if q["language"] != "en"]
    assert len(luganda) == 20
    for q in luganda:
        assert q["text"] and q["origin"] == "drafted"
        assert q["reviewed_by"] == "owner" and q["approved_by"] == "owner"
        assert evaltool.query_needs(q) == []


# --- query rules ---


def test_the_same_query_in_both_sets_is_refused(copy):
    tuning = (copy / "queries-tuning.jsonl").read_text(encoding="utf-8")
    first = json.loads(tuning.splitlines()[0])
    first["id"] = "q999"
    first["text"] = "  DUNKIRK!! "
    with open(copy / "queries-heldout.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(first) + "\n")
    assert any("leak the held-out set" in e for e in errors(copy))


def test_an_english_query_cannot_wait_for_text(copy):
    def blank(rows):
        rows[0]["text"] = None
        rows[0]["origin"] = None
        return rows

    rewrite(copy / "queries-tuning.jsonl", blank)
    assert any("only Luganda or mixed" in e for e in errors(copy))


def test_unknown_type_and_field_are_refused(copy):
    def spoil(rows):
        rows[0]["type"] = "vibes"
        rows[1]["expected"] = ["x"]
        return rows

    rewrite(copy / "queries-tuning.jsonl", spoil)
    found = errors(copy)
    assert any("type 'vibes'" in e for e in found)
    assert any("unknown field expected" in e for e in found)


def test_a_machine_cannot_approve_a_query(copy):
    def approve(rows):
        rows[0]["approved_by"] = "claude"
        return rows

    rewrite(copy / "queries-tuning.jsonl", approve)
    assert any("names a machine" in e for e in errors(copy))


def test_a_query_is_ready_after_approval_and_review():
    english = {"text": "dunkirk", "origin": "drafted", "language": "en"}
    assert evaltool.query_needs({**english, "approved_by": None}) == ["approval"]
    assert evaltool.query_needs({**english, "approved_by": "owner"}) == []
    luganda = {"text": "…", "origin": "reviewer", "language": "lg", "reviewed_by": None}
    assert evaltool.query_needs(luganda) == ["Luganda review"]
    assert evaltool.query_needs({"text": None}) == ["text"]


# --- judgement rules ---


@pytest.mark.parametrize(
    "fields, message",
    [
        ({"grade": 4}, "grade must be"),
        ({"grade": "3"}, "grade must be"),
        ({"grade": True}, "grade must be"),
        ({"judge": "gpt-judge"}, "names a machine"),
        ({"judge": "Willis Karugaba"}, "short role name"),
        ({"edition_id": "00000000-0000-0000-0000-000000000000"}, "isn't in catalogue"),
        ({"query_id": "q998"}, "no query q998"),
        ({"query_id": "q130"}, "no text to judge"),
        ({"judged_on": "yesterday"}, "judged_on"),
    ],
)
def test_bad_judgements_are_refused(copy, fields, message):
    make_placeholder(copy)
    add_judgements(copy, judgement(**fields))
    assert any(message in e for e in errors(copy))


def test_a_judge_grades_a_pair_once(copy):
    add_judgements(copy, judgement(), judgement(grade=2))
    assert any("judged this pair twice" in e for e in errors(copy))


def test_two_judges_may_grade_the_same_pair(copy):
    add_judgements(copy, judgement(), judgement(judge="lg-reviewer-1", grade=2))
    assert errors(copy) == []
    lines = evaltool.agreement_lines(evaltool.load(copy).judgements)
    assert lines == [
        "Agreement over 1 doubly judged pairs: 0% the same grade, 100% within one grade"
    ]


# --- freezing the held-out set ---


def frozen_copy(copy):
    def text_everywhere(rows):
        for r in rows:
            if r["language"] != "en":
                r["reviewed_by"] = "owner"
            r["approved_by"] = "owner"
        return rows

    rewrite(copy / "queries-heldout.jsonl", text_everywhere)
    evaltool.freeze(evaltool.load(copy))
    return copy


def test_freezing_needs_every_held_out_query_ready(copy):
    def unapprove(rows):
        rows[0]["approved_by"] = None
        return rows

    rewrite(copy / "queries-heldout.jsonl", unapprove)
    with pytest.raises(evaltool.DatasetError, match="still need text, approval"):
        evaltool.freeze(evaltool.load(copy))


def test_a_frozen_held_out_set_cannot_change(copy):
    frozen_copy(copy)
    assert errors(copy) == []

    def edit(rows):
        rows[0]["text"] = "sisu film"
        return rows

    rewrite(copy / "queries-heldout.jsonl", edit)
    assert any("changed after it was frozen" in e for e in errors(copy))


def test_the_freeze_ignores_line_endings(copy):
    frozen_copy(copy)
    path = copy / "queries-heldout.jsonl"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert errors(copy) == []


def test_tuning_queries_may_change_after_the_freeze(copy):
    frozen_copy(copy)

    def edit(rows):
        rows[0]["intent"] = "A clearer intent."
        return rows

    rewrite(copy / "queries-tuning.jsonl", edit)
    assert errors(copy) == []


# --- pools, sheets and import ---


def pool_titles(text, kind="exact_title"):
    dataset = evaltool.load(DATASET)
    query = {"text": text, "type": kind}
    return [(e["title"], e["vj"]) for e in evaltool.pool(query, dataset.catalogue)]


def test_a_pool_finds_a_misspelt_title():
    assert ("Captain America Brave New World", "VJ ICE P") in pool_titles(
        "captian america"
    )
    assert ("Dunkirk", "VJ ULIO") in pool_titles("dunkrik")


def test_a_pool_holds_every_vj_and_part_of_the_same_film():
    titles = pool_titles("jailer")
    assert ("Jailer 2", "VJ ICE P") in titles
    assert ("Jailer 2", "VJ SHIELD") in titles
    assert ("Jailer 2.2", "VJ ICE P") in titles
    assert ("Jailer 2 2", "VJ SHIELD") in titles


def test_a_vj_pool_holds_all_that_vjs_editions():
    titles = pool_titles("vj junior", kind="vj")
    dataset = evaltool.load(DATASET)
    juniors = sum(e["vj"] == "VJ JUNIOR" for e in dataset.catalogue)
    assert len(titles) == juniors
    assert all(vj == "VJ JUNIOR" for _, vj in titles)


def test_synopses_widen_a_descriptive_pool():
    dataset = evaltool.load(DATASET)
    query = {"text": "evacuation of soldiers from a beach", "type": "descriptive"}
    assert evaltool.pool(query, dataset.catalogue) == []
    synopses = {DUNKIRK: "The miraculous evacuation of Allied soldiers from a beach."}
    found = evaltool.pool(query, dataset.catalogue, synopses)
    assert [e["edition_id"] for e in found] == [DUNKIRK]


def test_a_sheet_skips_placeholders_and_pairs_already_judged(copy):
    make_placeholder(copy)
    add_judgements(copy, judgement())
    dataset = evaltool.load(copy)
    rows = evaltool.sheet_rows(dataset, "tuning", "owner")
    assert all(r["query_id"] != "q130" for r in rows)  # a Luganda placeholder
    assert ("q001", DUNKIRK) not in {(r["query_id"], r["edition_id"]) for r in rows}
    other = evaltool.sheet_rows(dataset, "tuning", "lg-reviewer-1")
    assert ("q001", DUNKIRK) in {(r["query_id"], r["edition_id"]) for r in other}


def graded_sheet(copy, tmp_path, grades):
    dataset = evaltool.load(copy)
    rows = [
        r
        for r in evaltool.sheet_rows(dataset, "tuning", None)
        if r["query_id"] == "q001"
    ]
    rows += [{**rows[0], "edition_id": e, "grade": ""} for e in grades if e != DUNKIRK]
    for r in rows:
        r["grade"] = grades.get(r["edition_id"], "")
    path = tmp_path / "sheet.csv"
    evaltool.write_sheet(path, rows)
    return path


def test_import_adds_only_graded_rows(copy, tmp_path):
    other = "aef6208c-303b-4a0e-b057-477cb98038eb"  # Evil Dead Burn, VJ Ice P
    path = graded_sheet(copy, tmp_path, {DUNKIRK: "3", other: ""})
    count = evaltool.import_sheet(evaltool.load(copy), path, "owner", "2026-12-12")
    assert count == 1
    saved = evaltool.load(copy).judgements
    assert [
        (j["query_id"], j["edition_id"], j["grade"], j["judge"]) for j in saved
    ] == [("q001", DUNKIRK, 3, "owner")]
    assert errors(copy) == []


def test_import_refuses_a_machine_judge(copy, tmp_path):
    path = graded_sheet(copy, tmp_path, {DUNKIRK: "3"})
    with pytest.raises(evaltool.DatasetError, match="names a machine"):
        evaltool.import_sheet(evaltool.load(copy), path, "claude", "2026-12-12")


def test_import_refuses_a_bad_grade_and_writes_nothing(copy, tmp_path):
    path = graded_sheet(copy, tmp_path, {DUNKIRK: "5"})
    with pytest.raises(evaltool.DatasetError, match="grade must be"):
        evaltool.import_sheet(evaltool.load(copy), path, "owner", "2026-12-12")
    assert evaltool.load(copy).judgements == []


def test_import_needs_replace_to_change_a_grade(copy, tmp_path):
    add_judgements(copy, judgement(grade=2))
    path = graded_sheet(copy, tmp_path, {DUNKIRK: "3"})
    with pytest.raises(evaltool.DatasetError, match="--replace"):
        evaltool.import_sheet(evaltool.load(copy), path, "owner", "2026-12-12")
    evaltool.import_sheet(
        evaltool.load(copy), path, "owner", "2026-12-12", replace=True
    )
    assert [j["grade"] for j in evaltool.load(copy).judgements] == [3]


def test_a_sheet_opens_in_excel_with_its_accents(tmp_path):
    path = tmp_path / "s.csv"
    evaltool.write_sheet(
        path, [{c: "" for c in evaltool.SHEET_COLUMNS} | {"title": "Ọkọ"}]
    )
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(path, encoding="utf-8-sig", newline="") as f:
        assert next(csv.DictReader(f))["title"] == "Ọkọ"


# --- snapshot ---


def test_a_removed_edition_stays_marked(copy):
    old = evaltool.load(copy).catalogue
    new = [
        {k: v for k, v in e.items() if not k.startswith("_")}
        for e in old
        if e["edition_id"] != DUNKIRK
    ]
    merged = evaltool.merge_snapshot(old, new)
    gone = [e for e in merged if e["edition_id"] == DUNKIRK]
    assert len(merged) == len(old)
    assert gone[0]["removed"] is True


def test_the_command_line_validates(capsys):
    assert evaltool.main(["--dataset", str(DATASET), "validate"]) == 0
    assert "valid" in capsys.readouterr().out


def test_a_sheet_refuses_a_database_missing_most_titles():
    dataset = evaltool.load(DATASET)
    seven = [{"edition_id": e["edition_id"]} for e in dataset.catalogue[:7]]
    total = len(dataset.catalogue)
    with pytest.raises(
        evaltool.DatasetError, match=f"only 7 of the snapshot's {total}"
    ):
        evaltool.check_same_catalogue(dataset, seven)
    everything = [{"edition_id": e["edition_id"]} for e in dataset.catalogue]
    evaltool.check_same_catalogue(dataset, everything)
