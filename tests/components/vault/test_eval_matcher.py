"""The CV eval's matcher and gates, on the gold list itself and planted mistakes."""

import math
from pathlib import Path
from typing import get_args

import pytest

from hirelight.components.vault.evals.matcher import match, match_details, scores
from hirelight.components.vault.evals.spec import (
    case_passes,
    contact_ok,
    gold,
    no_confirmed_facts,
    quotes_ok,
    tokens_ok,
)
from hirelight.components.vault.text import find_quote
from hirelight.connectors.files import FilesConnector
from hirelight.contracts import Evidence, Fact, FactKind

DOC = "/cv.tex"
EVIDENCE = Evidence(source_type="cv", source_ref=DOC, location="line 1", quote="Python")
CONTACT = {"name": "Hafiz Own", "email": "a@b.pk", "phone": "+92 300 0000000", "links": {}}


def _as_facts(texts: dict[str, str] | None = None) -> list[Fact]:
    """The gold list as proposed facts (ids = gold keys), with optional text changes."""
    texts = texts or {}
    return [
        Fact(
            id=g["key"],
            kind=g["kind"],
            text=texts.get(g["key"], g["text"]),
            part_of=g["parent"],
            proven_by=g["proven_by"],
            evidence=[EVIDENCE],
        )
        for g in gold()
    ]


def _outputs(facts: list[Fact], **extra: object) -> dict:
    return {
        "facts": [f.model_dump(mode="json") for f in facts],
        "documents": [{"status": "complete", "questions": []}],
        "sources": {DOC: "Python"},
        "contact": CONTACT,
    } | extra


def test_gold_list_has_57_facts_and_matches_itself_fully() -> None:
    assert len(gold()) == 57
    assert scores(gold(), _as_facts()) == {"recall": 1.0, "precision": 1.0, "skill_links": 1.0}


def test_layout_differences_still_match() -> None:
    changed = {
        "fact_exp01": "Teaching Assistant,  Data Structures at Punjab University College of "
        "Information Technology (PUCIT), Lahore, Jan 2026 – Present",
        "fact_skill_data_structures_algorithms": "Data Structures \\& Algorithms",
    }

    assert scores(gold(), _as_facts(changed))["recall"] == 1.0


def test_missing_fact_lowers_recall_and_extra_fact_lowers_precision() -> None:
    facts = _as_facts()
    missing = [f for f in facts if f.id != "fact_skill_kotlin"]
    extra = [*facts, Fact(kind="skill", text="Rust", evidence=[EVIDENCE])]

    assert scores(gold(), missing)["recall"] == 56 / 57
    assert scores(gold(), extra)["precision"] == 57 / 58


def test_bullet_under_the_wrong_parent_does_not_match() -> None:
    facts = [
        f.model_copy(update={"part_of": "fact_proj02"}) if f.id == "fact_proj01b1" else f
        for f in _as_facts()
    ]

    assert "fact_proj01b1" not in match(gold(), facts)


def test_unrelated_text_of_the_same_kind_does_not_match() -> None:
    facts = _as_facts({"fact_cert02": "Certified Kubernetes Administrator - CNCF (2025)"})

    assert "fact_cert02" not in match(gold(), facts)


def test_gates_catch_planted_mistakes() -> None:
    confirmed = Fact(kind="skill", text="Python", evidence=[EVIDENCE], status="confirmed")
    bad_quote = Fact(
        kind="skill", text="Rust", evidence=[EVIDENCE.model_copy(update={"quote": "Rust"})]
    )

    assert no_confirmed_facts(_outputs([confirmed]))["score"] == 0
    assert quotes_ok(_outputs([bad_quote]))["score"] == 0
    assert quotes_ok(_outputs(_as_facts()))["score"] == 1


def test_contact_must_equal_the_expected_one() -> None:
    expected = {"contact": CONTACT}
    invented = CONTACT | {"links": {"portfolio": "https://own.pucitconnect.me"}}
    rewritten = CONTACT | {"phone": "0300-0000000", "links": {}}

    assert contact_ok(_outputs([]), expected)["score"] == 1
    assert contact_ok(_outputs([], contact=invented), expected)["score"] == 0
    assert contact_ok(_outputs([], contact=None), expected)["score"] == 0
    assert contact_ok(_outputs([], contact=rewritten), expected)["score"] == 0


def test_case_passes_needs_complete_runs_and_few_questions() -> None:
    facts = _as_facts()

    assert case_passes(_outputs(facts), {})["score"] == 1
    incomplete = [{"status": "incomplete", "questions": []}]
    assert case_passes(_outputs(facts, documents=incomplete), {})["score"] == 0
    chatty = [{"status": "complete", "document_type": "cv", "questions": ["q1", "q2"]}]
    assert case_passes(_outputs(facts, documents=chatty), {})["score"] == 0


def test_failing_case_names_missed_and_extra_facts() -> None:
    facts = [f for f in _as_facts() if f.id != "fact_skill_kotlin"]
    facts.append(Fact(kind="skill", text="Rust", evidence=[EVIDENCE]))

    comment = case_passes(
        _outputs(
            facts,
            documents=[{"status": "complete", "document_type": "cv", "questions": ["q", "q"]}],
        ),
        {},
    )["comment"]

    assert "fact_skill_kotlin" in comment and "Rust" in comment


def test_tokens_ok_applies_budgets_by_file_type() -> None:
    def docs(*items: tuple[str, int]) -> dict:
        return _outputs(
            [],
            documents=[
                {"name": name, "input_tokens": tokens - 1000, "output_tokens": 1000}
                for name, tokens in items
            ],
        )

    assert tokens_ok(docs(("resume.tex", 80_000), ("resume.pdf", 78_000)))["score"] == 1
    assert tokens_ok(docs(("notes.txt", 500_000)))["score"] == 1  # no budget for other files
    assert tokens_ok(docs(("notes.md", 70_000)))["score"] == 1  # the planted note (V-003)
    assert tokens_ok(docs(("notes.md", 70_001)))["score"] == 0
    over = tokens_ok(docs(("resume.tex", 80_001), ("resume.pdf", 78_001)))
    assert over["score"] == 0
    assert "resume.tex 80001" in over["comment"] and "resume.pdf 78001" in over["comment"]


# The second pass: reworded bullets matched by embedding (D52).

ENTRY = {"key": "e1", "kind": "project", "text": "Bus Tracking System", "parent": None}
GOLD_BULLET = {"key": "e1b1", "kind": "project", "text": "Cut battery use by 30%", "parent": "e1"}


def _gold(*rows: dict) -> list:
    return [{"proven_by": []} | row for row in rows]


def _fact(fact_id: str, kind: str, text: str, part_of: str | None = None) -> Fact:
    return Fact(id=fact_id, kind=kind, text=text, part_of=part_of, evidence=[EVIDENCE])


def _embed_with(cosines: dict[str, float], calls: list[list[str]] | None = None):
    """A fake embedding: a text listed in `cosines` sits at that cosine to every other text;
    any other text is the reference direction."""

    def embed(texts: list[str]) -> list[list[float]]:
        if calls is not None:
            calls.append(texts)
        return [
            [cosines[t], math.sqrt(1 - cosines[t] ** 2)] if t in cosines else [1.0, 0.0]
            for t in texts
        ]

    return embed


def test_reworded_bullet_above_the_cut_off_pairs_under_its_parent() -> None:
    reworded = "Lowered the app's power draw thirty percent"
    proposed = [
        _fact("p1", "project", "Bus Tracking System"),
        _fact("p2", "project", reworded, "p1"),
    ]
    calls: list[list[str]] = []
    matched, pairs = match_details(
        _gold(ENTRY, GOLD_BULLET), proposed, embed=_embed_with({reworded: 0.9}, calls)
    )
    assert matched == {"e1": "p1", "e1b1": "p2"}
    assert pairs == {"e1b1": pytest.approx(0.9)}
    assert len(calls) == 1
    assert match(_gold(ENTRY, GOLD_BULLET), proposed) == {"e1": "p1"}  # no embed, no pass


def test_bullet_below_the_cut_off_does_not_pair() -> None:
    reworded = "Something loosely related"
    proposed = [
        _fact("p1", "project", "Bus Tracking System"),
        _fact("p2", "project", reworded, "p1"),
    ]
    matched, pairs = match_details(
        _gold(ENTRY, GOLD_BULLET), proposed, embed=_embed_with({reworded: 0.8})
    )
    assert matched == {"e1": "p1"}
    assert pairs == {}


def test_bullet_under_another_entry_never_pairs() -> None:
    other = {"key": "e2", "kind": "project", "text": "HomeServe Mobile App", "parent": None}
    proposed = [
        _fact("p1", "project", "Bus Tracking System"),
        _fact("p3", "project", "HomeServe Mobile App"),
        _fact("p2", "project", "Lowered power draw", "p3"),
    ]
    matched, _ = match_details(_gold(ENTRY, other, GOLD_BULLET), proposed, embed=_embed_with({}))
    assert "e1b1" not in matched


def test_entries_skills_and_certificates_never_pair_by_embedding() -> None:
    gold_rows = _gold(
        ENTRY,
        {"key": "s1", "kind": "skill", "text": "SQL", "parent": None},
        {"key": "c1", "kind": "certificate", "text": "Kaggle Intro to ML", "parent": None},
    )
    proposed = [
        _fact("p1", "project", "University transit app"),
        _fact("p2", "skill", "PL/SQL"),
        _fact("p3", "certificate", "Kaggle Intermediate ML"),
    ]
    matched, pairs = match_details(gold_rows, proposed, embed=_embed_with({}))  # all cosine 1.0
    assert matched == {}
    assert pairs == {}


def test_one_proposed_bullet_pairs_with_one_gold_bullet_best_first() -> None:
    second = {"key": "e1b2", "kind": "project", "text": "Sub-2-second updates", "parent": "e1"}
    proposed = [
        _fact("p1", "project", "Bus Tracking System"),
        _fact("p2", "project", "Faster", "p1"),
    ]
    texts = {GOLD_BULLET["text"]: 0.95, second["text"]: 0.85}
    matched, pairs = match_details(
        _gold(ENTRY, GOLD_BULLET, second), proposed, embed=_embed_with(texts)
    )
    assert matched == {"e1": "p1", "e1b1": "p2"}
    assert list(pairs) == ["e1b1"]


def test_scores_pass_the_embedding_through() -> None:
    reworded = "Lowered the app's power draw thirty percent"
    proposed = [
        _fact("p1", "project", "Bus Tracking System"),
        _fact("p2", "project", reworded, "p1"),
    ]
    got = scores(_gold(ENTRY, GOLD_BULLET), proposed, embed=_embed_with({reworded: 0.9}))
    assert got["recall"] == 1.0
    assert got["precision"] == 1.0


# The second CV's gold list (D52).


def test_second_gold_list_is_well_formed_and_matches_itself() -> None:
    rows = gold("abdullah_gold.json")
    keys = {g["key"] for g in rows}
    kinds = set(get_args(FactKind))
    assert len(rows) == 48
    assert all(g["kind"] in kinds for g in rows)
    assert all(g["parent"] in keys for g in rows if g["parent"])
    assert all(link in keys for g in rows for link in g["proven_by"])
    facts = [
        _fact(g["key"], g["kind"], g["text"], g["parent"]).model_copy(
            update={"proven_by": g["proven_by"]}
        )
        for g in rows
    ]
    assert scores(rows, facts) == {"recall": 1.0, "precision": 1.0, "skill_links": 1.0}


def test_second_gold_list_quotes_occur_in_the_pdf() -> None:
    pdf = Path(__file__).parents[3] / "fixtures" / "master" / "Abdullah-Zulfiqar-resume.pdf"
    text = FilesConnector().fetch(pdf).documents[0].text
    quoted = [
        g
        for g in gold("abdullah_gold.json")
        if g["parent"] or g["kind"] in ("skill", "certificate", "achievement")
    ]
    assert len(quoted) == 41
    assert [g["key"] for g in quoted if find_quote(text, g["text"]) is None] == []
