"""Behaviour of the shared contract models: defaults, ids and validation rules."""

import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest
from pydantic import ValidationError

from hirelight.contracts import (
    CONTRACTS,
    Evidence,
    Fact,
    IngestReport,
    JobPosting,
    Preferences,
    Profile,
    QuestionOption,
    VaultQuestion,
    new_id,
    utc_now,
)

Loader = Callable[[str], dict[str, Any]]

CV_EVIDENCE = Evidence(source_type="cv", source_ref="data/resume.tex", location="line 1")


def make_fact(**overrides: Any) -> Fact:
    """A valid fact; keyword arguments replace fields."""
    return Fact(**{"kind": "skill", "text": "Python", "evidence": [CV_EVIDENCE], **overrides})


def test_new_id_format() -> None:
    assert re.fullmatch(r"fact_[0-9a-f]{8}", new_id("fact"))
    assert new_id("job") != new_id("job")


def test_fact_defaults() -> None:
    fact = make_fact()

    assert fact.status == "proposed"
    assert fact.proposed_by == "vault"
    assert fact.id.startswith("fact_")
    assert fact.created_at.tzinfo is not None


def test_preferences_defaults() -> None:
    preferences = Preferences()

    assert preferences.daily_send_cap == 10
    assert preferences.salary_floor_pkr_monthly is None
    assert preferences.remote_ok is True


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_unknown_field_rejected(name: str, load_fixture: Loader) -> None:
    data = load_fixture(name) | {"not_a_field": "x"}

    with pytest.raises(ValidationError, match="not_a_field"):
        CONTRACTS[name].model_validate(data)


def test_wrong_schema_version_rejected(load_fixture: Loader) -> None:
    with pytest.raises(ValidationError, match="schema_version"):
        Profile.model_validate(load_fixture("profile") | {"schema_version": 2})


def test_fact_requires_evidence_and_text() -> None:
    with pytest.raises(ValidationError, match="evidence"):
        make_fact(evidence=[])
    with pytest.raises(ValidationError, match="text"):
        make_fact(text="")


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValidationError, match="created_at"):
        make_fact(created_at=datetime(2026, 12, 4))


def test_job_url_required_unless_pasted() -> None:
    pasted = JobPosting(title="Engineer", description="...", source="pasted")
    assert pasted.source_url is None

    with pytest.raises(ValidationError, match="source_url"):
        JobPosting(title="Engineer", description="...", source="mustakbil")


def test_profile_rejects_duplicate_fact_ids(load_fixture: Loader) -> None:
    data = load_fixture("profile")
    data["facts"].append(data["facts"][0])

    with pytest.raises(ValidationError, match=data["facts"][0]["id"]):
        Profile.model_validate(data)


@pytest.mark.parametrize("link_field", ["part_of", "proven_by"])
def test_profile_rejects_dangling_links(link_field: str, load_fixture: Loader) -> None:
    data = load_fixture("profile")
    data["facts"][0][link_field] = "fact_missing" if link_field == "part_of" else ["fact_missing"]

    with pytest.raises(ValidationError, match="fact_missing"):
        Profile.model_validate(data)


def test_vault_question_answer_matches_status() -> None:
    with pytest.raises(ValidationError, match="answer"):
        VaultQuestion(question="Which months?", context="CV line 151", status="answered")
    with pytest.raises(ValidationError, match="answer"):
        VaultQuestion(question="Which months?", context="CV line 151", answer="Jan to Dec")


def _option(text: str) -> QuestionOption:
    return QuestionOption(label=text, fact_id="fact_exp01", text=text)


def test_v1_question_is_read_as_v2_ambiguity(load_fixture: Loader) -> None:
    """Questions stored before V-003 still load, as ambiguity questions with no options."""
    stored = load_fixture("vault_question")
    stored["schema_version"] = 1
    for key in ("kind", "field", "options", "chosen_option", "dismiss_reason"):
        del stored[key]

    question = VaultQuestion.model_validate(stored)

    assert (question.schema_version, question.kind, question.options) == (2, "ambiguity", [])


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"kind": "conflict", "options": [_option("a")]}, "two options"),
        (
            {"kind": "conflict", "options": [_option("a"), _option("b")], "chosen_option": 2},
            "one of",
        ),
        ({"dismiss_reason": "not now"}, "open question"),
        ({"status": "dismissed"}, "dismissed"),
        ({"status": "dismissed", "answered_at": utc_now(), "answer": "x"}, "dismissed"),
    ],
)
def test_vault_question_v2_rules(fields: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        VaultQuestion(question="Which dates?", context="notes line 3", **fields)


def test_vault_question_v2_accepts_an_answered_conflict() -> None:
    question = VaultQuestion(
        question="Which dates?",
        context="notes line 3",
        kind="conflict",
        options=[_option("Jan 2026"), _option("Sep 2025")],
        status="answered",
        answer="Sep 2025",
        chosen_option=1,
        answered_at=utc_now(),
    )

    assert VaultQuestion.model_validate_json(question.model_dump_json()) == question


def test_profile_round_trips_through_json(load_fixture: Loader) -> None:
    profile = Profile.model_validate(load_fixture("profile"))

    assert Profile.model_validate_json(profile.model_dump_json()) == profile


def test_v1_fact_is_read_as_v2(load_fixture: Loader) -> None:
    """Facts stored before V-002 still load; v2 only added `original_text`."""
    stored = load_fixture("fact")
    stored["schema_version"] = 1
    del stored["original_text"]

    fact = Fact.model_validate(stored)

    assert fact.schema_version == 2
    assert fact.original_text is None


def test_v1_profile_is_read_with_v2_facts(load_fixture: Loader) -> None:
    profile = load_fixture("profile")
    for fact in profile["facts"]:
        fact["schema_version"] = 1
        del fact["original_text"]

    assert all(f.schema_version == 2 for f in Profile.model_validate(profile).facts)


@pytest.mark.parametrize("version", [3, 4])
def test_older_ingest_report_is_read_as_v5(load_fixture: Loader, version: int) -> None:
    """Reports from before V-005 still load; v4 and v5 only added document types."""
    stored = load_fixture("ingest_report") | {"schema_version": version}

    assert IngestReport.model_validate(stored).schema_version == 5


@pytest.mark.parametrize(
    "document_type", ["certificate", "transcript", "project_doc", "notes", "github"]
)
def test_ingest_report_accepts_document_types(load_fixture: Loader, document_type: str) -> None:
    report = load_fixture("ingest_report")
    report["documents"][0]["document_type"] = document_type

    assert IngestReport.model_validate(report).documents[0].document_type == document_type


def test_ingest_report_rejects_unknown_document_type(load_fixture: Loader) -> None:
    report = load_fixture("ingest_report")
    report["documents"][0]["document_type"] = "receipt"

    with pytest.raises(ValidationError, match="document_type"):
        IngestReport.model_validate(report)
