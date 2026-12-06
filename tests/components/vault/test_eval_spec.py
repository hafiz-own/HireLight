"""The vault eval's V-003 gates, scored on hand-made outputs (no model, no ingest)."""

import json
from pathlib import Path
from typing import Any

import pytest

from hirelight.components.vault.evals import spec
from hirelight.components.vault.evals.spec import (
    case_passes,
    conflicts_found,
    contact_ok,
    gold,
    no_duplicate_of_option,
    no_overwrite,
    questions_ok,
    recall,
    unneeded_questions,
)
from hirelight.contracts import Evidence, Fact, QuestionOption, VaultQuestion
from hirelight.evals import EvalError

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

    assert result["score"] == 0.75 and "fact_proj02" in result["comment"]


def test_an_agent_question_counts_for_a_guard_conflict() -> None:
    """The agent asked about the dates itself (no field): the user is still asked."""
    outputs = _outputs(_question("fact_exp01", None), *FOUR[1:])

    assert conflicts_found(outputs, PLANTED)["score"] == 1


def test_a_question_on_the_entry_does_not_count_for_its_bullet() -> None:
    """The live 3/4 run: a dates question about the entry is not the "40 students" one."""
    outputs = _outputs(FOUR[0], FOUR[1], _question("fact_exp01", None), FOUR[3])

    result = conflicts_found(outputs, PLANTED)

    assert result["score"] == 0.75 and "fact_exp01b1" in result["comment"]


def test_the_bullet_question_asked_first_is_not_taken_by_its_entry() -> None:
    """Live V-009 (3 runs): the "40 students" question came before the dates one; the
    entry's dates conflict took it through the entry-to-bullet match, so the bullet looked
    unasked. A question citing the target itself is matched first."""
    outputs = _outputs(FOUR[1], FOUR[2], FOUR[0], FOUR[3])

    assert conflicts_found(outputs, PLANTED)["score"] == 1


def test_questions_on_the_first_document_do_not_count() -> None:
    first = {**_question("fact_proj02", None), "source_document_id": "doc_cv"}

    assert conflicts_found(_outputs(*FOUR[:3], first), PLANTED)["score"] == 0.75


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


# V-008: each case's own gold list, the second CV, the preflight (D52).

SECOND = {"gold": "abdullah_gold.json"}
SECOND_CONTACT = {
    "name": "Abdullah Zulfiqar",
    "email": "abdullahzulfiqar580@gmail.com",
    "phone": "(+92) 3211227229",
    "links": {},
}


def _second_facts(drop: int = 0) -> list[Fact]:
    rows = gold("abdullah_gold.json")
    return [
        Fact(id=g["key"], kind=g["kind"], text=g["text"], part_of=g["parent"], evidence=[CV])
        for g in rows[drop:]
    ]


def _cv_outputs(facts: list[Fact]) -> dict[str, Any]:
    return {
        "facts": [f.model_dump(mode="json") for f in facts],
        "documents": [{"status": "complete", "document_type": "cv", "questions": []}],
    }


def test_cases_score_against_the_gold_list_they_name() -> None:
    outputs = _cv_outputs(_second_facts())
    assert recall(outputs, SECOND)["score"] == 1.0
    assert case_passes(outputs, SECOND)["score"] == 1
    assert recall(outputs, {"gold": "cv_gold.json"})["score"] < 0.5  # only shared skills


def test_second_cv_below_recall_fails_its_case() -> None:
    outputs = _cv_outputs(_second_facts(drop=5))  # 43 of 48 = 0.896
    assert recall(outputs, SECOND)["score"] < 0.9
    assert case_passes(outputs, SECOND)["score"] == 0


def test_second_cv_contact_has_no_links() -> None:
    outputs = {"contact": SECOND_CONTACT}
    assert contact_ok(outputs, {"contact": SECOND_CONTACT})["score"] == 1


def test_embedding_pairs_are_listed_for_audit(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = gold("abdullah_gold.json")
    reworded = "Cut the tracker's battery drain by 30% with scheduled GPS"
    facts = [
        f.model_copy(update={"text": reworded}) if f.id == "fact_proj03b2" else f
        for f in _second_facts()
    ]

    def embed(texts: list[str]) -> list[list[float]]:
        target = next(g["text"] for g in rows if g["key"] == "fact_proj03b2")
        return [[1.0, 0.0] if t in (target, reworded) else [0.0, 1.0] for t in texts]

    monkeypatch.setattr(spec, "_embed", embed)
    result = recall(_cv_outputs(facts), SECOND)
    assert result["score"] == 1.0
    assert 'embed: fact_proj03b2 ~ "Cut the tracker' in result["comment"]
    assert "embed: fact_proj03b2" in case_passes(_cv_outputs(facts), SECOND)["comment"]


def test_preflight_refuses_when_ollama_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    def down(texts: list[str]) -> list[list[float]]:
        raise ConnectionError("refused")

    monkeypatch.setattr(spec, "_embed", down)
    with pytest.raises(EvalError, match="needs Ollama"):
        spec._preflight()


def test_preflight_passes_with_embeddings_up() -> None:
    spec._preflight()  # the autouse fake embedding answers


@pytest.mark.parametrize("outputs", [{}, {"gold": "nope.json"}])
def test_preflight_refuses_a_case_without_a_known_gold_list(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, outputs: dict
) -> None:
    (tmp_path / "dataset.jsonl").write_text(
        json.dumps({"inputs": {"files": []}, "outputs": outputs}) + "\n"
    )
    monkeypatch.setattr(spec, "HERE", tmp_path)
    with pytest.raises(EvalError, match="line 1: unknown gold list"):
        spec._preflight()


def test_spec_repeats_and_preflights() -> None:
    assert spec.SPEC.repetitions == 3
    assert spec.SPEC.preflight is spec._preflight


def test_planted_case_is_judged_by_the_conflict_gates_not_case_passes() -> None:
    """The note adds facts the gold list lacks; precision there is not CV extraction (D52)."""
    outputs = _cv_outputs([])
    assert case_passes(outputs, PLANTED)["score"] == 1
    assert case_passes(outputs, {})["score"] == 0


def test_conflicts_are_judged_over_the_planted_case_runs() -> None:
    gate = next(t for t in spec.SPEC.thresholds if t.metric == "conflicts_found")
    assert (gate.op, gate.value, gate.hard, gate.cases) == (">=", 0.9, False, (spec.PLANTED_CASE,))
    assert spec.PLANTED_CASE in (spec.HERE / "dataset.jsonl").read_text()


def test_eval_store_survives_parallel_writes_and_reads() -> None:
    """The live GitHub crash (D52 part F): tool calls write while others read the store."""
    from concurrent.futures import ThreadPoolExecutor

    from hirelight.storage import load_facts, put_fact

    store = spec.eval_store()

    def write(n: int) -> None:
        put_fact(store, Fact(id=f"fact_{n}", kind="skill", text=f"Skill {n}", evidence=[CV]))

    def read(_: int) -> int:
        return len(load_facts(store))

    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [pool.submit(write, n) for n in range(200)]
        jobs += [pool.submit(read, n) for n in range(200)]
        for job in jobs:
            job.result()
    assert len(load_facts(store)) == 200
