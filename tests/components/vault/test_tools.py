"""The vault tools' checks: every write is validated in code, and nothing is confirmed."""

from collections.abc import Callable

import pytest
from langgraph.store.memory import InMemoryStore

from rizzume.components.vault.tools import TOOLS, VaultRun
from rizzume.contracts import Contact, SourceDocument
from rizzume.storage import get_contact, load_facts, load_questions, put_contact

BULLET = "Conducted lab sessions and mentored 100+ students"
RunFor = Callable[..., VaultRun]


def _id(reply: str) -> str:
    """The fact id at the start of a `propose_fact` reply (`<id>: <start of text>`)."""
    return reply.split(":")[0]


def test_propose_fact_stores_a_proposed_fact_with_code_built_evidence(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)

    reply = run.propose_fact("experience", BULLET + ".", quote=BULLET, details={"n": 100})

    [fact] = load_facts(store)
    assert reply == f"{fact.id}: {fact.text[:60]}"
    assert fact.status == "proposed"
    assert fact.details == {"n": "100"}
    assert fact.evidence[0].model_dump() == {
        "source_type": "cv",
        "source_ref": cv_tex.uri,
        "location": "line 140",
        "quote": BULLET,
    }
    assert run.result.facts_proposed == [fact.id]


def test_pdf_quote_across_a_wrapped_line_gets_a_page(
    run_for: RunFor, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    quote = "core data structures, providing technical feedback"

    run_for(cv_pdf).propose_fact("experience", "Mentored students.", quote=quote)

    assert load_facts(store)[0].evidence[0].location == "page 1"


def test_other_documents_give_file_evidence(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run_for(cv_tex, document_type="other").propose_fact("skill", "Python", quote="Python")

    assert load_facts(store)[0].evidence[0].source_type == "file"


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"kind": "hobby"}, "kind must be one of"),
        ({"text": "  "}, "text is empty"),
        ({"quote": "mentored 500 students"}, "quote not found"),
        ({"part_of": "fact_missing"}, "unknown fact id"),
        ({"proven_by": ["fact_missing"]}, "unknown fact id"),
        ({"existing_fact_id": "fact_missing"}, "unknown fact id"),
    ],
)
def test_propose_fact_refusals_store_nothing(
    kwargs: dict, error: str, run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    call = {"kind": "experience", "text": BULLET, "quote": BULLET} | kwargs

    reply = run_for(cv_tex).propose_fact(**call)

    assert reply.startswith("Error:") and error in reply
    assert load_facts(store) == []


def test_propose_fact_needs_classification_first(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_tex, document_type=None).propose_fact("skill", "Python", quote="Python")

    assert "classify the document first" in reply
    assert load_facts(store) == []


def test_exact_duplicate_is_refused_with_the_existing_id(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)
    first = _id(run.propose_fact("skill", "Python", quote="Python"))

    reply = run.propose_fact("skill", " python ", quote="Python")

    assert reply.startswith("Error:") and first in reply
    assert len(load_facts(store)) == 1


def test_near_duplicate_from_another_format_is_refused(
    run_for: RunFor, cv_tex: SourceDocument, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    """The .tex and PDF write the same entry with different punctuation and dashes."""
    tex_text = "Bachelor of Computer Science, PUCIT, Sep, 2023 -- Present"
    first = _id(run_for(cv_tex).propose_fact("education", tex_text, quote="Sep, 2023"))

    reply = run_for(cv_pdf).propose_fact(
        "education",
        "Bachelor of Computer Science PUCIT (Sep 2023 \u2013 Present)",
        quote="Sep, 2023",
    )

    assert reply.startswith("Error:") and first in reply
    assert len(load_facts(store)) == 1


def test_different_skills_that_differ_only_in_symbols_are_kept(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)
    run.propose_fact("skill", "C/C++", quote="C/C++")

    reply = run.propose_fact("skill", "C++", quote="C++")

    assert not reply.startswith("Error")
    assert len(load_facts(store)) == 2


def test_existing_fact_id_adds_evidence_instead_of_a_second_fact(
    run_for: RunFor, cv_tex: SourceDocument, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    fact_id = _id(run_for(cv_tex).propose_fact("experience", BULLET, quote=BULLET))
    pdf_run = run_for(cv_pdf)

    reply = pdf_run.propose_fact("experience", BULLET, quote=BULLET, existing_fact_id=fact_id)

    [fact] = load_facts(store)
    assert reply == f"{fact_id} (evidence added)"
    assert [e.location for e in fact.evidence] == ["line 140", "page 1"]
    assert pdf_run.result.facts_unchanged == [fact_id]
    assert pdf_run.result.facts_proposed == []


def test_links_to_facts_from_the_same_run(run_for: RunFor, cv_tex: SourceDocument) -> None:
    run = run_for(cv_tex)
    role = _id(run.propose_fact("experience", "Teaching Assistant", quote="Teaching Assistant"))

    bullet = run.propose_fact("experience", BULLET, quote=BULLET, part_of=role)
    skill = run.propose_fact("skill", "Python", quote="Python", proven_by=[role])

    assert not bullet.startswith("Error") and not skill.startswith("Error")


def test_find_facts_filters_by_kind_and_query(run_for: RunFor, cv_tex: SourceDocument) -> None:
    run = run_for(cv_tex)
    python = _id(run.propose_fact("skill", "Python", quote="Python"))
    run.propose_fact("skill", "Kotlin", quote="Kotlin")
    run.propose_fact("experience", BULLET, quote=BULLET)

    assert run.find_facts(kind="skill", query="pyth") == f"{python} | skill | proposed | Python"
    assert run.find_facts(kind="skill").count("\n") == 1
    assert run.find_facts(query="nothing like this") == "No facts found."


def test_ask_question_stores_an_open_question(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)

    question_id = run.ask_question("Which months?", "Only years given.", [])

    [question] = load_questions(store)
    assert question.id == question_id == run.result.questions[0]
    assert question.status == "open"
    assert question.source_document_id == cv_tex.id


def test_ignore_is_recorded_for_the_report(run_for: RunFor, cv_tex: SourceDocument) -> None:
    run = run_for(cv_tex)

    run.ignore("LaTeX preamble", "layout code")

    assert run.result.ignored[0].item == "LaTeX preamble"


HEADER = {
    "name": "Hafiz Own",
    "quote": "Hafiz Own",
    "email": "ownmustafvi92@gmail.com",
    "phone": "+92 326 0706350",
    "links": {
        "GitHub": "https://github.com/hafiz-own",
        "portfolio": "https://own.pucitconnect.me/",
    },
}


def test_propose_contact_saves_when_none_is_stored(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)

    assert run.propose_contact(**HEADER) == "Contact saved."

    contact = get_contact(store)
    assert contact.email == "ownmustafvi92@gmail.com"
    assert set(contact.links) == {"github", "portfolio"}
    assert run.result.contact == "saved"


def test_propose_contact_never_overwrites(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    put_contact(store, Contact(name="Hafiz Own", email="old@example.com"))
    run = run_for(cv_tex)

    reply = run.propose_contact(**HEADER)

    assert "nothing changed" in reply
    assert get_contact(store).email == "old@example.com"
    assert run.result.contact == "differs"
    assert "email" in run.result.contact_differs


def test_same_contact_again_is_unchanged(run_for: RunFor, cv_tex: SourceDocument) -> None:
    run_for(cv_tex).propose_contact(**HEADER)
    run = run_for(cv_tex)

    assert run.propose_contact(**HEADER) == "Contact unchanged."
    assert run.result.contact == "unchanged"


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"email": "someone@else.com"}, "email"),
        ({"phone": "+92 300 1234567"}, "phone"),
        ({"links": {"twitter": "https://x.com/hafiz"}}, "links.twitter"),
        ({"quote": "Not in the CV"}, "quote"),
    ],
)
def test_propose_contact_refuses_values_not_in_the_text(
    change: dict, field: str, run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_tex).propose_contact(**(HEADER | change))

    assert reply.startswith("Error:") and field in reply
    assert get_contact(store) is None


def test_pdf_has_no_portfolio_url(
    run_for: RunFor, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_pdf).propose_contact(**HEADER)

    assert "links.portfolio" in reply
    assert get_contact(store) is None


def test_no_tool_or_method_sets_a_status() -> None:
    for vault_tool in TOOLS:
        assert "status" not in vault_tool.tool_call_schema.model_json_schema()["properties"]


def test_quote_at_the_very_start_of_the_text_counts(
    run_for: RunFor, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    """The PDF text starts with the name: offset 0 is a match, not a miss."""
    reply = run_for(cv_pdf).propose_contact(name="Hafiz Own", quote="Hafiz Own")

    assert reply == "Contact saved."
    assert get_contact(store).name == "Hafiz Own"
