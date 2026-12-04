"""The vault eval's V-003 gates, scored on hand-made outputs (no model, no ingest)."""

from typing import Any

import pytest

from rizzume.components.vault.evals.spec import (
    conflicts_found,
    gold,
    no_duplicate_of_option,
    no_overwrite,
    questions_ok,
    unneeded_questions,
)
from rizzume.contracts import Evidence, Fact, QuestionOption, VaultQuestion

PLANTED = {
    "planted": [
        {"gold": "fact_exp01", "field": "dates"},
        {"gold": "fact_edu01", "field": "cgpa"},
        {"gold": "fact_exp01b1", "field": None},
        {"gold": "fact_proj02", "field": None},
    ]
}
CV = Evidence(source_type="cv", source_ref="resume.tex", quote="x")
NOTE = Evidence(source_type="file", source_ref="notes.md", quote="y")


def _gold_facts() -> list[dict[str, Any]]:
    """The gold list as stored facts, with the gold keys as ids."""
    return [
        Fact(
            id=g["key"], kind=g["kind"], text=g["text"], part_of=g["parent"], evidence=[CV]
        ).model_dump(mode="json")
        for g in gold()
    ]


def _question(related: str, field: str | None, new_text: str = "new") -> dict[str, Any]:
    options = [
        QuestionOption(label="keep", fact_id=related, text="old"),
        QuestionOption(label="new", fact_id=related, text=new_text, evidence=NOTE),
    ]
    return VaultQuestion(
        kind="conflict",
        question=f"Which {field or 'one'} for {related}?",
        context="notes.md",
        related_fact_ids=[related],
        field=field,
        options=options,
        source_document_id="doc_note",
    ).model_dump(mode="json")


def _outputs(*questions: dict[str, Any], facts: list[dict] | None = None) -> dict[str, Any]:
    stored = _gold_facts()
    return {
        "facts": facts if facts is not None else stored,
        "snapshot": stored,
        "questions": list(questions),
        "later_documents": ["doc_note"],
        "documents": [],
    }


FOUR = (
    _question("fact_exp01", "dates"),
    _question("fact_edu01", "cgpa"),
    _question("fact_exp01b1", None),
    _question("fact_proj02b1", None),  # a bullet counts for its entry
)


def test_all_planted_found_and_nothing_unneeded() -> None:
    outputs = _outputs(*FOUR)

    assert conflicts_found(outputs, PLANTED)["score"] == 1
    assert unneeded_questions(outputs, PLANTED)["score"] == 1


def test_a_missed_conflict_fails_and_a_wrong_field_does_not_count() -> None:
    outputs = _outputs(*FOUR[:3], _question("fact_proj02", "dates"))

    result = conflicts_found(outputs, PLANTED)

    assert result["score"] == 0 and "fact_proj02" in result["comment"]


def test_an_agent_question_counts_for_a_guard_conflict() -> None:
    """The agent asked about the dates itself (no field): the user is still asked."""
    outputs = _outputs(_question("fact_exp01", None), *FOUR[1:])

    assert conflicts_found(outputs, PLANTED)["score"] == 1


def test_a_question_on_the_entry_does_not_count_for_its_bullet() -> None:
    """The live 3/4 run: a dates question about the entry is not the "40 students" one."""
    outputs = _outputs(FOUR[0], FOUR[1], _question("fact_exp01", None), FOUR[3])

    result = conflicts_found(outputs, PLANTED)

    assert result["score"] == 0 and "fact_exp01b1" in result["comment"]


def test_questions_on_the_first_document_do_not_count() -> None:
    first = {**_question("fact_proj02", None), "source_document_id": "doc_cv"}

    assert conflicts_found(_outputs(*FOUR[:3], first), PLANTED)["score"] == 0


def test_two_extra_questions_are_unneeded() -> None:
    extra = (_question("fact_proj03", None), _question("fact_proj04", None))

    assert unneeded_questions(_outputs(*FOUR, extra[0]), PLANTED)["score"] == 1
    assert unneeded_questions(_outputs(*FOUR, *extra), PLANTED)["score"] == 0


def test_cases_without_planted_conflicts_pass_the_conflict_gates() -> None:
    assert conflicts_found(_outputs(), {})["score"] == 1
    assert unneeded_questions(_outputs(), {})["score"] == 1


@pytest.mark.parametrize(
    "change",
    [{"text": "changed"}, {"details": {"dates": "Sep 2025"}}, {"status": "rejected"}],
)
def test_no_overwrite_fails_on_a_changed_fact(change: dict[str, Any]) -> None:
    facts = _gold_facts()
    facts[1] = {**facts[1], **change}

    assert no_overwrite(_outputs(facts=facts))["score"] == 0


def test_no_overwrite_allows_more_evidence_and_new_facts() -> None:
    facts = _gold_facts()
    facts[1] = {**facts[1], "evidence": [*facts[1]["evidence"], NOTE.model_dump(mode="json")]}
    new = Fact(kind="other", text="new", evidence=[NOTE]).model_dump(mode="json")

    assert no_overwrite(_outputs(facts=[*facts, new]))["score"] == 1


def test_no_duplicate_of_option() -> None:
    question = _question("fact_exp01b1", None, new_text="Mentored about 40 students.")
    copy = Fact(kind="experience", text="Mentored about 40 students", evidence=[NOTE])
    other = Fact(kind="other", text="Plays chess", evidence=[NOTE])

    with_copy = _outputs(question, facts=[*_gold_facts(), copy.model_dump(mode="json")])
    without = _outputs(question, facts=[*_gold_facts(), other.model_dump(mode="json")])

    assert no_duplicate_of_option(with_copy)["score"] == 0
    assert no_duplicate_of_option(without)["score"] == 1


def test_questions_ok_counts_cv_documents_only() -> None:
    documents = [
        {"document_type": "cv", "questions": ["q1"]},
        {"document_type": "other", "questions": ["q2", "q3", "q4"]},
    ]

    assert questions_ok({"documents": documents})["score"] == 1
    documents[0]["questions"] = ["q1", "q2"]
    assert questions_ok({"documents": documents})["score"] == 0
