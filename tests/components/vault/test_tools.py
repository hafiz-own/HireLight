"""The vault tools' checks: every write is validated in code, and nothing is confirmed."""

from collections.abc import Callable

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.tools import TOOLS, Bullet, SkillItem, VaultRun
from hirelight.contracts import Contact, SourceDocument
from hirelight.storage import get_contact, load_facts, load_questions, put_contact, put_fact

BULLET = "Conducted lab sessions and mentored 100+ students"
TA = "Teaching Assistant, Data Structures"
LANGUAGES = "Python, C/C++, Java, Kotlin, JavaScript"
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


def test_github_runs_give_github_evidence_with_the_repo_url(store: InMemoryStore) -> None:
    text = (
        "Repository: me/one\none languages: Python 100%\n"
        "Repository: me/two\ntwo languages: Python 100%\n"
    )
    batch = SourceDocument(
        connector="github",
        name="github: me",
        uri="https://github.com/me",
        media_type="text/markdown",
        text=text,
    )
    run = VaultRun.start(batch, store=store, document_type="github")

    run.propose_fact("project", "two", quote="two languages: Python 100%")

    assert load_facts(store)[0].evidence[0].model_dump() == {
        "source_type": "github",
        "source_ref": "https://github.com/me/two",
        "location": "me/two, line 4",
        "quote": "two languages: Python 100%",
    }


def test_classify_refuses_github(run_for: RunFor, cv_tex: SourceDocument) -> None:
    """Only code sets `github`; a file can never be classified as one (V-005)."""
    run = run_for(cv_tex, document_type=None)

    assert run.classify("github", "repo").startswith("Error: document_type must be one of")


def test_a_github_batch_cannot_be_reclassified(store: InMemoryStore) -> None:
    batch = SourceDocument(
        connector="github", name="b", uri="u", media_type="text/markdown", text="Repository: me/a"
    )
    run = VaultRun.start(batch, store=store, document_type="github")

    reply = run.classify("project_doc", "a write-up")

    assert reply.startswith("Error:")
    assert run.document_type == run.result.document_type == "github"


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


def test_exact_duplicate_adds_evidence_instead_of_a_second_fact(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    first = _id(run_for(cv_tex).propose_fact("skill", "Python", quote="Python"))
    again = run_for(cv_tex)

    reply = again.propose_fact("skill", " python ", quote="Python")

    assert reply == f"{first}: Python (evidence added)"
    assert len(load_facts(store)) == 1
    assert again.result.facts_unchanged == [first]


def test_fact_edited_by_the_user_matches_its_document_wording(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    """After a user edit, a re-ingest of the same words adds evidence instead of a new fact."""
    first = _id(run_for(cv_tex).propose_fact("experience", BULLET, quote=BULLET))
    [fact] = load_facts(store)
    put_fact(
        store, fact.model_copy(update={"text": "Mentored 100+ students", "original_text": BULLET})
    )
    again = run_for(cv_tex)

    reply = again.propose_fact("experience", BULLET, quote=BULLET)

    assert reply.startswith(f"{first}: Mentored")
    assert len(load_facts(store)) == 1
    assert again.result.facts_unchanged == [first]


def test_near_duplicate_from_another_format_adds_evidence(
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

    [fact] = load_facts(store)
    assert _id(reply) == first and reply.endswith("(evidence added)")
    assert [e.location for e in fact.evidence] == ["line 128", "page 1"]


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
    assert reply == f"{fact_id}: {BULLET[:60]} (evidence added)"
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


def test_propose_contact_refuses_a_bare_handle_as_a_link(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    """A handle occurs in the text but is not a link (D52, the second CV's 'LinkedIn: name')."""
    reply = run_for(cv_tex).propose_contact(**(HEADER | {"links": {"linkedin": "hafiz-own"}}))

    assert reply.startswith("Error:")
    assert "links.linkedin (not a URL)" in reply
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


# --- propose_entry and propose_skills (V-001b) ---


def _entry(run: VaultRun, *bullets: Bullet, **kwargs: object) -> str:
    kwargs.setdefault("details", {"org": "PUCIT", "role": TA})
    return run.propose_entry("experience", TA, quote=TA, bullets=list(bullets), **kwargs)


def test_propose_entry_links_bullets_to_the_entry(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)

    details = {"org": "PUCIT", "role": TA}
    reply = _entry(run, Bullet(text=BULLET, quote=BULLET), details=details)

    header_line, bullet_line = reply.splitlines()
    facts = {fact.id: fact for fact in load_facts(store)}
    header, bullet = facts[_id(header_line)], facts[_id(bullet_line)]
    assert (header.part_of, bullet.part_of) == (None, header.id)
    assert header.details == details
    assert bullet.evidence[0].location == "line 140"
    assert run.result.facts_proposed == [header.id, bullet.id]


def test_entry_with_a_bad_header_quote_stores_nothing(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_tex).propose_entry(
        "experience", TA, quote="Head of Data", bullets=[Bullet(text=BULLET, quote=BULLET)]
    )

    assert reply.startswith("Error: quote not found")
    assert load_facts(store) == []


def test_propose_entry_refuses_a_kind_that_is_not_an_entry(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_tex).propose_entry("skill", "Python", quote="Python")

    assert reply.startswith("Error: kind must be one of education")
    assert load_facts(store) == []


def test_bad_bullet_quote_refuses_only_that_bullet(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = _entry(
        run_for(cv_tex),
        Bullet(text="Mentored 500 students", quote="mentored 500 students"),
        Bullet(text=BULLET, quote=BULLET),
    )

    assert "bullet 1 refused: Error: quote not found" in reply
    assert sorted(fact.text for fact in load_facts(store)) == [BULLET, TA]


def test_repeated_entry_adds_evidence_instead_of_facts(
    run_for: RunFor, cv_tex: SourceDocument, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    _entry(run_for(cv_tex), Bullet(text=BULLET, quote=BULLET))
    pdf_run = run_for(cv_pdf)

    reply = _entry(pdf_run, Bullet(text=BULLET + ".", quote=BULLET))

    assert len(load_facts(store)) == 2
    assert all(line.endswith("(evidence added)") for line in reply.splitlines())
    assert pdf_run.result.facts_proposed == []
    assert len(pdf_run.result.facts_unchanged) == 2
    assert all(len(fact.evidence) == 2 for fact in load_facts(store))


def test_existing_fact_id_hangs_new_bullets_under_the_stored_entry(
    run_for: RunFor, cv_tex: SourceDocument, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    entry_id = _id(_entry(run_for(cv_tex)))

    reply = run_for(cv_pdf).propose_entry(
        "experience",
        "TA for Data Structures",  # other wording, so only the id links it
        quote=TA,
        bullets=[Bullet(text=BULLET, quote=BULLET)],
        existing_fact_id=entry_id,
    )

    bullet = next(f for f in load_facts(store) if f.text == BULLET)
    assert _id(reply) == entry_id
    assert bullet.part_of == entry_id
    assert len(load_facts(store)) == 2


def test_same_bullet_text_under_another_parent_is_a_new_fact(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)
    _entry(run, Bullet(text=BULLET, quote=BULLET))
    other = "Teaching Assistant, Discrete Structures"

    run.propose_entry(
        "experience",
        other,
        quote=other,
        bullets=[Bullet(text=BULLET, quote=BULLET)],
        details={"org": "PUCIT", "role": other},
    )

    assert [fact.text for fact in load_facts(store)].count(BULLET) == 2


def test_propose_skills_stores_each_item_with_category(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)
    role = _id(_entry(run))

    reply = run.propose_skills(
        "Programming Languages",
        LANGUAGES,
        [SkillItem(text="Python", proven_by=[role]), SkillItem(text="C/C++")],
    )

    skills = {f.text: f for f in load_facts(store) if f.kind == "skill"}
    assert len(reply.splitlines()) == 2
    assert set(skills) == {"Python", "C/C++"}
    assert skills["Python"].proven_by == [role]
    assert skills["C/C++"].details == {"category": "Programming Languages"}
    assert skills["C/C++"].evidence[0].quote == LANGUAGES


def test_skill_not_in_the_line_or_with_unknown_proof_is_refused_alone(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_tex).propose_skills(
        "Programming Languages",
        LANGUAGES,
        [
            SkillItem(text="Rust"),
            SkillItem(text="Java", proven_by=["fact_missing"]),
            SkillItem(text="Kotlin"),
        ],
    )

    assert '"Rust" refused: not in the quoted line' in reply
    assert '"Java" refused: Error: unknown fact id' in reply
    assert [fact.text for fact in load_facts(store)] == ["Kotlin"]


@pytest.mark.parametrize("category", ["Interests & hobbies", "Hobbies", "Skills"])
def test_interests_line_is_never_skills(
    category: str, run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    """An interests line is one `other` fact, never skills (D52, 6 of 12 live runs)."""
    quote = next(line for line in cv_tex.text.splitlines() if "Interests" in line).strip()

    reply = run_for(cv_tex).propose_skills(category, quote, [SkillItem(text="Touch Typing")])

    assert reply.startswith("Error: an interests or hobbies line")
    assert load_facts(store) == []


def test_skills_line_quote_not_in_text_stores_nothing(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    reply = run_for(cv_tex).propose_skills("Languages", "Python, Rust", [SkillItem(text="Python")])

    assert reply.startswith("Error: quote not found")
    assert load_facts(store) == []


def test_skill_already_stored_gets_evidence(
    run_for: RunFor, cv_tex: SourceDocument, cv_pdf: SourceDocument, store: InMemoryStore
) -> None:
    first = _id(run_for(cv_tex).propose_fact("skill", "Kotlin", quote="Kotlin"))

    reply = run_for(cv_pdf).propose_skills("Languages", "Kotlin", [SkillItem(text="Kotlin")])

    [fact] = load_facts(store)
    assert reply == f"{first}: Kotlin (evidence added)"
    assert len(fact.evidence) == 2


def test_stored_skill_gains_new_proven_by_links_only(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    """A skill seen again with a new project keeps its links and adds that one (V-005)."""
    run = run_for(cv_tex)
    old, new, gone = (
        _id(run.propose_fact("project", t, quote=t))
        for t in ["Space Invaders", "Dots and Boxes", "Inventory Management System"]
    )
    rejected = next(f for f in load_facts(store) if f.id == gone)
    put_fact(store, rejected.model_copy(update={"status": "rejected"}))
    skill = _id(run.propose_fact("skill", "Python", quote="Python", proven_by=[old]))

    reply = run.propose_skills(
        "Languages", LANGUAGES, [SkillItem(text="Python", proven_by=[new, gone])]
    )

    assert reply == f"{skill}: Python (evidence added)"
    assert next(f for f in load_facts(store) if f.id == skill).proven_by == [old, new]


def test_new_tools_need_classification_first(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex, document_type=None)

    assert "classify the document first" in _entry(run)
    assert "classify the document first" in run.propose_skills(
        "Languages", LANGUAGES, [SkillItem(text="Python")]
    )
    assert load_facts(store) == []


# --- document types and the holder's name (V-004) ---

CERTIFICATE = """\
Certificate of Completion
Awarded to {holder}
Tools of the Trade: Linux and SQL
"""


def _certificate(holder: str) -> SourceDocument:
    text = CERTIFICATE.format(holder=holder)
    return SourceDocument(
        connector="files", name="cert.txt", uri="cert.txt", media_type="text/plain", text=text
    )


def _with_contact(store: InMemoryStore, name: str = "Hafiz Own") -> None:
    put_contact(store, Contact(name=name))


@pytest.mark.parametrize(
    "document_type", ["cv", "certificate", "transcript", "project_doc", "notes", "other"]
)
def test_classify_accepts_the_six_types(
    document_type: str, run_for: RunFor, store: InMemoryStore
) -> None:
    _with_contact(store)
    run = run_for(_certificate("Hafiz Own"), document_type=None)

    reply = run.classify(document_type, "test", holder_name="Hafiz Own")

    assert reply.startswith(f"Classified as {document_type}")
    assert run.result.document_type == document_type


def test_classify_refuses_an_unknown_type(run_for: RunFor) -> None:
    run = run_for(_certificate("Hafiz Own"), document_type=None)

    assert run.classify("receipt", "test").startswith("Error: document_type must be one of")
    assert run.document_type is None


@pytest.mark.parametrize("document_type", ["certificate", "transcript"])
def test_issued_documents_need_the_holder_name(document_type: str, run_for: RunFor) -> None:
    run = run_for(_certificate("Hafiz Own"), document_type=None)

    assert "needs holder_name" in run.classify(document_type, "test", holder_name="  ")
    assert run.document_type is None


@pytest.mark.parametrize(
    ("holder", "words"),
    [
        ("HAFIZ MUHAMMAD OWN MUSTAFVI", "issued to the user"),
        ("Mr. H. Own", "issued to the user"),
        ("Hafiz Muhammad Mustafvi", "only partly matches the user's (Hafiz Own)"),
    ],
)
def test_holder_that_is_or_may_be_the_user_allows_proposals(
    holder: str, words: str, run_for: RunFor, store: InMemoryStore
) -> None:
    _with_contact(store)
    run = run_for(_certificate(holder), document_type=None)

    assert words in run.classify("certificate", "test", holder_name=holder)
    reply = run.propose_fact(
        "certificate", "Tools of the Trade: Linux and SQL", quote="Tools of the Trade"
    )
    assert not reply.startswith("Error"), reply


def test_someone_elses_document_records_nothing(run_for: RunFor, store: InMemoryStore) -> None:
    _with_contact(store)
    run = run_for(_certificate("Ayesha Khan"), document_type=None)

    reply = run.classify("certificate", "test", holder_name="Ayesha Khan")

    assert "Finish now" in reply
    assert [(i.item, i.reason) for i in run.result.ignored] == [
        ("whole document", "issued to Ayesha Khan, not the user (Hafiz Own)")
    ]
    replies = [
        run.propose_fact("certificate", "Linux and SQL", quote="Tools of the Trade"),
        run.propose_entry("education", "Linux and SQL", quote="Tools of the Trade"),
        run.propose_skills("Tools", "Tools of the Trade: Linux and SQL", [SkillItem(text="SQL")]),
        run.propose_contact("Ayesha Khan", quote="Awarded to Ayesha Khan"),
    ]
    assert all(r.startswith("Error: this document is not the user's") for r in replies)
    assert load_facts(store) == []
    assert get_contact(store).name == "Hafiz Own"


def test_no_stored_contact_asks_and_allows_proposals(run_for: RunFor, store: InMemoryStore) -> None:
    run = run_for(_certificate("Hafiz Own"), document_type=None)

    assert "no name is stored" in run.classify("certificate", "test", holder_name="Hafiz Own")
    assert not run.propose_fact("certificate", "Linux and SQL", quote="Linux and SQL").startswith(
        "Error"
    )


@pytest.mark.parametrize(("document_type", "source"), [("cv", "cv"), ("certificate", "file")])
def test_only_a_cv_gives_cv_evidence(
    document_type: str, source: str, run_for: RunFor, store: InMemoryStore
) -> None:
    run_for(_certificate("Hafiz Own"), document_type=document_type).propose_fact(
        "certificate", "Linux and SQL", quote="Linux and SQL"
    )

    assert load_facts(store)[0].evidence[0].source_type == source
