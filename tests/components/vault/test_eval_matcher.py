"""The CV eval's matcher and gates, on the gold list itself and planted mistakes."""

from rizzume.components.vault.evals.matcher import match, scores
from rizzume.components.vault.evals.spec import (
    case_passes,
    contact_ok,
    gold,
    no_confirmed_facts,
    quotes_ok,
    tokens_ok,
)
from rizzume.contracts import Evidence, Fact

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

    assert case_passes(_outputs(facts))["score"] == 1
    incomplete = [{"status": "incomplete", "questions": []}]
    assert case_passes(_outputs(facts, documents=incomplete))["score"] == 0
    chatty = [{"status": "complete", "document_type": "cv", "questions": ["q1", "q2"]}]
    assert case_passes(_outputs(facts, documents=chatty))["score"] == 0


def test_failing_case_names_missed_and_extra_facts() -> None:
    facts = [f for f in _as_facts() if f.id != "fact_skill_kotlin"]
    facts.append(Fact(kind="skill", text="Rust", evidence=[EVIDENCE]))

    comment = case_passes(
        _outputs(
            facts,
            documents=[{"status": "complete", "document_type": "cv", "questions": ["q", "q"]}],
        )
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

    assert tokens_ok(docs(("resume.tex", 80_000), ("resume.pdf", 60_000)))["score"] == 1
    assert tokens_ok(docs(("notes.txt", 500_000)))["score"] == 1  # no budget for other files
    assert tokens_ok(docs(("notes.md", 70_000)))["score"] == 1  # the planted note (V-003)
    assert tokens_ok(docs(("notes.md", 70_001)))["score"] == 0
    over = tokens_ok(docs(("resume.tex", 80_001), ("resume.pdf", 60_001)))
    assert over["score"] == 0
    assert "resume.tex 80001" in over["comment"] and "resume.pdf 60001" in over["comment"]
