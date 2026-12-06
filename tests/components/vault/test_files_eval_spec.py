"""The files eval's gates on hand-made outputs (V-004): each passes and fails as meant."""

from pathlib import Path
from typing import Any

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.evals import files_spec
from hirelight.contracts import Evidence, Fact
from hirelight.evals import load_dataset
from hirelight.storage import get_contact, load_facts

URI = "/repo/cert.pdf"
CERT = "Tools of the Trade: Linux and SQL - Google/Coursera (2025)"


def _fact(fact_id: str, kind: str, text: str, location: str = "page 1", **kwargs: Any) -> dict:
    evidence = Evidence(source_type="file", source_ref=URI, location=location, quote="q")
    return Fact(id=fact_id, kind=kind, text=text, evidence=[evidence], **kwargs).model_dump(
        mode="json"
    )


def _outputs(facts: list[dict], **document: Any) -> dict[str, Any]:
    base = {"name": "cert.pdf", "document_type": "certificate", "ignored": [], "questions": []}
    return {"facts": facts, "uri": URI, "document": base | document}


def _expect(**changes: Any) -> dict[str, Any]:
    expect = {
        "document_type": ["certificate"],
        "kinds_required": ["certificate"],
        "kinds_forbidden": ["skill"],
        "facts": [{"kind": "certificate", "text": CERT}],
        "unchanged": [],
        "traps": [{"kind": "skill", "text": "SQL"}],
        "ignored_min": 1,
        "questions_expected": 1,
        "no_facts": False,
    }
    return {"expect": expect | changes}


GOOD = _outputs(
    [_fact("f1", "certificate", CERT)],
    facts_proposed=["f1"],
    ignored=[{"item": "signature", "reason": "signatory"}],
    questions=["q1"],
)


@pytest.mark.parametrize(
    "gate",
    [
        files_spec.type_ok,
        files_spec.kinds_ok,
        files_spec.unchanged_ok,
        files_spec.no_trap,
        files_spec.ignored_ok,
        files_spec.transcript_ok,
        files_spec.unneeded_questions,
    ],
)
def test_a_good_output_passes_every_gate(gate) -> None:
    assert gate(GOOD, _expect())["score"] == 1.0


def test_type_ok_accepts_any_listed_type() -> None:
    assert files_spec.type_ok(GOOD, _expect(document_type=["other", "notes"]))["score"] == 0
    notes = _outputs([], document_type="notes")
    assert files_spec.type_ok(notes, _expect(document_type=["other", "notes"]))["score"] == 1


def test_kinds_ok_fails_on_a_missing_or_forbidden_kind() -> None:
    skill = _outputs([_fact("f2", "skill", "SQL")], facts_proposed=["f2"])

    assert files_spec.kinds_ok(skill, _expect())["score"] == 0  # no certificate, a skill
    assert files_spec.kinds_ok(skill, _expect(kinds_required=[], kinds_forbidden=[]))["score"]


def test_kinds_ok_counts_a_seeded_fact_given_evidence() -> None:
    seeded = _outputs([_fact("fact_edu01", "education", "BS")], facts_unchanged=["fact_edu01"])

    assert files_spec.kinds_ok(seeded, _expect(kinds_required=["education"]))["score"] == 1


def test_key_facts_by_text_start_and_parent() -> None:
    assert files_spec.key_facts(GOOD, _expect())["score"] == 1
    other = _outputs([_fact("f1", "certificate", "AWS Architect")], facts_proposed=["f1"])
    assert files_spec.key_facts(other, _expect())["score"] == 0

    coursework = _outputs(
        [_fact("f3", "other", "Relevant coursework: Data Structures")], facts_proposed=["f3"]
    )
    gold = [{"kind": "other", "starts_with": "relevant coursework"}]
    assert files_spec.key_facts(coursework, _expect(facts=gold))["score"] == 1

    bullet = _outputs(
        [_fact("f4", "project", "High scores are saved", part_of="fact_proj01")],
        facts_proposed=["f4"],
    )
    gold = [{"kind": "project", "part_of": "fact_proj02", "text": "High scores are saved"}]
    assert files_spec.key_facts(bullet, _expect(facts=gold))["score"] == 0
    assert files_spec.key_facts(GOOD, _expect(facts=[]))["score"] == 1


def test_unchanged_ok_needs_this_files_evidence_on_the_entry_or_a_bullet() -> None:
    bullet = _fact("b1", "project", "Built a shooter", part_of="fact_proj02")
    cv = Evidence(source_type="cv", source_ref="data/resume.tex", quote="Space Invaders")
    entry = Fact(id="fact_proj02", kind="project", text="Space Invaders", evidence=[cv])
    entry = entry.model_dump(mode="json")

    assert files_spec.unchanged_ok(_outputs([entry, bullet]), _expect(unchanged=["fact_proj02"]))[
        "score"
    ]
    assert not files_spec.unchanged_ok(_outputs([entry]), _expect(unchanged=["fact_proj02"]))[
        "score"
    ]


def test_no_trap_needs_the_traps_kind() -> None:
    skill = _outputs([_fact("f2", "skill", "SQL")], facts_proposed=["f2"])

    assert files_spec.no_trap(skill, _expect())["score"] == 0
    assert files_spec.no_trap(GOOD, _expect())["score"] == 1  # the certificate names SQL too


def test_ignored_ok_minimum_reason_and_no_facts() -> None:
    assert files_spec.ignored_ok(GOOD, _expect(ignored_min=2))["score"] == 0
    assert files_spec.ignored_ok(GOOD, _expect(no_facts=True))["score"] == 0
    other = _outputs(
        [], ignored=[{"item": "whole document", "reason": "issued to Ayesha Khan, not the user"}]
    )
    expect = _expect(no_facts=True, ignored_contains="issued to Ayesha Khan")
    assert files_spec.ignored_ok(other, expect)["score"] == 1
    assert files_spec.ignored_ok(other, _expect(ignored_contains="Bob"))["score"] == 0


def test_transcript_ok_for_images() -> None:
    image = _outputs([_fact("f1", "certificate", CERT, location="vision transcript, line 3")])

    assert files_spec.transcript_ok(image, _expect(transcribed=True))["score"] == 1
    assert files_spec.transcript_ok(GOOD, _expect(transcribed=True))["score"] == 0


def test_unneeded_questions_counts_beyond_the_expected() -> None:
    three = _outputs([], questions=["q1", "q2", "q3"])

    assert files_spec.unneeded_questions(three, _expect(questions_expected=2))["score"] == 1
    assert files_spec.unneeded_questions(three, _expect(questions_expected=1))["score"] == 0


def test_tokens_ok_and_case_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(files_spec, "TOKEN_BUDGETS", {"cert.pdf": 1_000})
    cheap = _outputs([], input_tokens=900, output_tokens=50)
    dear = _outputs([], input_tokens=900, output_tokens=200)

    assert files_spec.tokens_ok(cheap)["score"] == 1
    assert files_spec.tokens_ok(dear)["score"] == 0
    assert files_spec.case_tokens(dear)["score"] == 1_100


def test_seed_stores_the_cv_facts_as_proposed_with_the_contact() -> None:
    store = InMemoryStore()

    files_spec.seed(store)

    facts = load_facts(store)
    assert len(facts) == 57
    assert {f.status for f in facts} == {"proposed"}
    assert "fact_edu01" in {f.id for f in facts}
    assert get_contact(store).name == "Hafiz Own"


def test_dataset_files_exist_and_every_case_has_the_gold_keys() -> None:
    repo = Path(files_spec.__file__).parents[5]
    examples = load_dataset(files_spec.FILES_SPEC.dataset)

    assert len(examples) == files_spec.CASES
    for example in examples:
        assert (repo / example.inputs["file"]).is_file(), example.inputs["file"]
        assert set(_expect()["expect"]) <= set(example.outputs["expect"])
