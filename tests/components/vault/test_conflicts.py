"""Conflicts become questions, never overwrites or second copies (V-003, D47).

The guard and the question checks run in code, so they are tested through `VaultRun`
directly, with bitbyte's confirmed profile stored first.
"""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault import conflicts
from hirelight.components.vault.tools import Bullet, NewValue, SkillItem, VaultRun
from hirelight.contracts import Evidence, Fact, Profile, SourceDocument, utc_now
from hirelight.storage import load_facts, load_questions, put_fact, put_question

PROFILE = Path(__file__).parents[3] / "fixtures" / "contracts" / "profile.json"
NOTE = """\
My notes (planted test data).
I have been a Teaching Assistant, Data Structures at PUCIT since Sep 2025.
In the labs I mentored about 40 students.
My CGPA is 3.45/4.00 in the Bachelor of Computer Science.
Text-to-Scene Generator now lives at https://github.com/hafiz-own/scenes.
"""
TA = "Teaching Assistant, Data Structures"
TA_LINE = "Teaching Assistant, Data Structures at PUCIT since Sep 2025"
PUCIT = "Punjab University College of Information Technology (PUCIT)"
RunFor = Callable[..., VaultRun]


@pytest.fixture
def stored(store: InMemoryStore) -> dict[str, Fact]:
    """bitbyte's 57 confirmed facts from the profile fixture, in the store."""
    facts = Profile.model_validate_json(PROFILE.read_text()).facts
    for fact in facts:
        put_fact(store, fact)
    return {fact.id: fact for fact in facts}


@pytest.fixture
def note() -> SourceDocument:
    """A planted note that contradicts the CV."""
    return SourceDocument(
        connector="files", name="notes.md", uri="notes.md", media_type="text/markdown", text=NOTE
    )


def _facts(store: InMemoryStore) -> dict[str, Fact]:
    return {fact.id: fact for fact in load_facts(store)}


def _ta(run: VaultRun, dates: str = "Sep 2025 - Present", **kwargs: object) -> str:
    """Propose the Data Structures TA role from the note with `dates`."""
    details = {"org": "PUCIT", "role": TA, "dates": dates}
    return run.propose_entry(
        "experience", f"{TA} at PUCIT, {dates}", quote=TA_LINE, details=details, **kwargs
    )


# --- the guard ---


def test_same_job_with_other_dates_is_a_question_not_a_second_entry(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(note, "other")

    reply = _ta(run)

    [question] = load_questions(store)
    assert _facts(store) == stored  # nothing new, nothing changed
    assert reply.startswith('Conflict: fact_exp01 has dates "Jan 2026 - Present"')
    assert question.id in reply and run.result.questions == [question.id]
    assert (question.kind, question.field, question.status) == ("conflict", "dates", "open")
    assert question.related_fact_ids == ["fact_exp01"]
    keep, new = question.options
    exp01 = stored["fact_exp01"]
    assert (keep.fact_id, keep.text, keep.details, keep.evidence) == (
        "fact_exp01",
        exp01.text,
        exp01.details,
        None,
    )
    assert new.text == f"{TA} at PUCIT, Sep 2025 - Present"
    assert new.details == {**exp01.details, "dates": "Sep 2025 - Present"}
    assert new.evidence is not None and new.evidence.quote == TA_LINE
    assert new.label.endswith("(notes.md, line 2)")


def test_education_cgpa_and_project_link_conflicts(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(note, "other")

    run.propose_entry(
        "education",
        "Bachelor of Computer Science, CGPA 3.45/4.00",
        quote="My CGPA is 3.45/4.00",
        details={
            "org": "University of the Punjab - PUCIT",
            "degree": "Bachelor of Computer Science",
            "cgpa": "3.45/4.00",
        },
    )
    run.propose_entry(
        "project",
        "Text-to-Scene Generator project",
        quote="Text-to-Scene Generator now lives",
        details={"name": "Text-to-Scene Generator", "link": "https://github.com/hafiz-own/scenes"},
    )

    fields = {(q.related_fact_ids[0], q.field) for q in load_questions(store)}
    assert fields == {("fact_edu01", "cgpa"), ("fact_proj01", "link")}
    assert _facts(store) == stored


def test_two_differing_details_make_two_questions(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run_for(note, "other").propose_entry(
        "education",
        "Bachelor of Computer Science",
        quote="My CGPA is 3.45/4.00",
        details={
            "org": "PUCIT",
            "degree": "Bachelor of Computer Science",
            "cgpa": "3.45/4.00",
            "dates": "Sep 2022 - Present",
        },
    )

    assert sorted(q.field or "" for q in load_questions(store)) == ["cgpa", "dates"]


def test_bullets_of_a_conflicting_entry_go_under_the_stored_entry(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    same = stored["fact_exp01b1"]
    run = run_for(cv_tex)

    run.propose_entry(
        "experience",
        f"{TA} at PUCIT",
        quote=TA,
        details={"org": PUCIT, "role": TA, "dates": "Sep 2025 - Present"},
        bullets=[
            Bullet(text=same.text, quote="mentored 100+ students"),
            Bullet(text="Conducted lab sessions.", quote="Conducted lab sessions"),
        ],
    )

    facts = _facts(store)
    [new] = [f for f in facts.values() if f.id not in stored]
    assert (new.part_of, new.status, new.text) == (
        "fact_exp01",
        "proposed",
        "Conducted lab sessions.",
    )
    assert len(facts[same.id].evidence) == len(same.evidence) + 1
    assert len(load_questions(store)) == 1


def test_two_roles_at_one_org_are_two_entries(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)
    run.propose_entry(
        "experience",
        TA,
        quote=TA,
        details={"org": PUCIT, "role": TA, "dates": "Jan 2026 - Present"},
    )

    run.propose_entry(
        "experience",
        "Teaching Assistant, Discrete Structures",
        quote="Teaching Assistant, Discrete Structures",
        details={
            "org": PUCIT,
            "role": "Teaching Assistant, Discrete Structures",
            "dates": "Nov 2024 - March 2025",
        },
    )

    assert len(load_facts(store)) == 2
    assert load_questions(store) == []


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("March 2025", "Mar 2025"),
        ("Jan 2026 - Present", "Jan 2026 – Current"),
        ("Sep 2023 - Present", "Sep, 2023 – Present"),
        ("Sept 2023", "September 2023"),
    ],
)
def test_same_dates_written_differently(a: str, b: str) -> None:
    assert conflicts.same_date(a, b)


def test_different_dates_differ() -> None:
    assert not conflicts.same_date("Sep 2025 - Present", "Jan 2026 - Present")


def test_a_missing_date_is_never_a_conflict(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run_for(note, "other").propose_entry(
        "experience", TA, quote=TA_LINE, details={"org": "PUCIT", "role": TA}
    )

    assert load_questions(store) == []


def test_two_matching_stored_entries_mean_no_guard(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    twin = stored["fact_exp01"].model_copy(update={"id": "fact_exp01twin", "text": "TA at PUCIT"})
    put_fact(store, twin)

    _ta(run_for(note, "other"))

    assert load_questions(store) == []


def test_real_tex_and_pdf_details_agree(
    run_for: RunFor, cv_pdf: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    """Re-proposing every CV entry with the dates and CGPA the PDF prints asks nothing."""
    run = run_for(cv_pdf)
    entries = [f for f in stored.values() if f.part_of is None and f.kind in conflicts.COMPARED]

    for entry in entries:
        label = entry.details.get("role") or entry.details.get("degree") or entry.details["name"]
        details = {**entry.details, **_printed(cv_pdf.text, label)}
        run.propose_entry(entry.kind, entry.text, quote=label, details=details)

    assert len(entries) == 8
    assert load_questions(store) == []
    assert _facts(store).keys() == stored.keys()


def _printed(pdf_text: str, label: str) -> dict[str, str]:
    """The dates and CGPA on the PDF line that starts with `label` (projects have none)."""
    line = next(line for line in pdf_text.splitlines() if line.startswith(label))
    rest = line.removeprefix(label)
    printed = {}
    if cgpa := re.search(r"CGPA:\s*(\S+)", rest):
        printed["cgpa"] = cgpa.group(1)
        rest = rest[cgpa.end() :]
    if re.search(r"\d{4}", rest):
        printed["dates"] = rest.strip()
    return printed


def test_existing_fact_id_with_other_dates_asks_and_adds_no_evidence(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(note, "other")

    run.propose_entry(
        "experience",
        "TA since Sep 2025",
        quote=TA_LINE,
        details={"dates": "since Sep 2025"},
        existing_fact_id="fact_exp01",
    )

    [question] = load_questions(store)
    assert question.field == "dates"
    assert _facts(store)["fact_exp01"] == stored["fact_exp01"]


# --- questions from the agent ---


def test_agent_conflict_gets_a_keep_option_and_code_built_evidence(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(note, "other")

    question_id = run.ask_question(
        "40 or 100+ students?",
        "The note gives a different number.",
        [],
        "conflict",
        [
            NewValue(
                fact_id="fact_exp01b1",
                text="Mentored about 40 students.",
                quote="mentored about 40 students",
            )
        ],
    )

    [question] = load_questions(store)
    assert question.id == question_id
    assert question.related_fact_ids == ["fact_exp01b1"]
    assert question.options[0] == conflicts.keep_option(stored["fact_exp01b1"])
    new = question.options[1]
    assert new.details == stored["fact_exp01b1"].details
    assert new.evidence is not None
    assert (new.evidence.source_ref, new.evidence.location) == ("notes.md", "line 3")


@pytest.mark.parametrize(
    ("kind", "options", "error"),
    [
        ("conflict", [NewValue(fact_id="fact_exp01b1", text="x", quote="not in it")], "quote"),
        ("conflict", [NewValue(fact_id="fact_nope", text="x", quote="about 40")], "unknown"),
        ("conflict", [], "needs options"),
        ("conflict", [NewValue(fact_id="fact_exp01b1", text=" ", quote="about 40")], "empty"),
        ("ambiguity", [NewValue(fact_id="fact_exp01b1", text="x", quote="about 40")], "only"),
    ],
)
def test_ask_question_refusals_store_nothing(
    run_for: RunFor,
    note: SourceDocument,
    store: InMemoryStore,
    stored: dict[str, Fact],
    kind: str,
    options: list[NewValue],
    error: str,
) -> None:
    reply = run_for(note, "other").ask_question("Which?", "note", [], kind, options)

    assert reply.startswith("Error:") and error in reply
    assert load_questions(store) == []


def test_conflict_with_a_rejected_fact_and_an_empty_question_are_refused(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    put_fact(store, stored["fact_exp01b1"].model_copy(update={"status": "rejected"}))
    run = run_for(note, "other")
    option = NewValue(fact_id="fact_exp01b1", text="40 students", quote="about 40")

    assert "rejected" in run.ask_question("Which?", "note", [], "conflict", [option])
    assert run.ask_question("  ", "note", []).startswith("Error:")
    assert load_questions(store) == []


# --- never re-ask, no second copy ---


@pytest.mark.parametrize("decided", ["open", "answered", "dismissed"])
def test_the_same_conflict_is_asked_once_whatever_its_status(
    run_for: RunFor,
    note: SourceDocument,
    store: InMemoryStore,
    stored: dict[str, Fact],
    decided: str,
) -> None:
    _ta(run_for(note, "other"))
    [first] = load_questions(store)
    if decided != "open":
        update = {"status": decided, "answered_at": utc_now()}
        if decided == "answered":
            update |= {"answer": "keep", "chosen_option": 0}
        put_question(store, first.model_copy(update=update))

    reply = _ta(run_for(note, "other"))

    assert reply == f"Already asked ({first.id}, {decided}); nothing stored."
    assert len(load_questions(store)) == 1


def test_a_third_value_is_a_new_question(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    _ta(run_for(note, "other"))
    _ta(run_for(note, "other"), dates="Oct 2025 - Present")

    assert len(load_questions(store)) == 2


def test_the_same_agent_question_is_asked_once(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    first = run_for(note, "other").ask_question("Was it a team project?", "note", ["fact_proj02"])
    again = run_for(note, "other").ask_question("Was it a team project", "", ["fact_proj02"])

    assert again == f"Already asked ({first}, open); nothing stored."


def test_a_value_in_an_open_question_is_not_proposed_too(
    run_for: RunFor, cv_tex: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(cv_tex)
    question_id = run.ask_question(
        "Kotlin or Kotlin?",
        "test",
        [],
        "conflict",
        [NewValue(fact_id="fact_skill_kotlin", text="Kotlin", quote="Kotlin")],
    )
    bullet_text = "Conducted lab sessions"
    run.ask_question(
        "Which wording?",
        "test",
        [],
        "conflict",
        [NewValue(fact_id="fact_exp01b1", text=bullet_text, quote=bullet_text)],
    )

    refused = f"already in question {question_id}"
    assert refused in run.propose_fact("skill", "Kotlin", quote="Kotlin")
    skills = run.propose_skills(
        "Languages",
        "Python, C/C++, Java, Kotlin, JavaScript",
        [SkillItem(text="Kotlin"), SkillItem(text="Java")],
    )
    assert refused in skills and "fact_skill_java" in skills
    entry = run.propose_entry(
        "experience",
        TA,
        quote=TA,
        bullets=[Bullet(text=bullet_text, quote=bullet_text)],
        existing_fact_id="fact_exp01",
    )
    assert "bullet 1 refused: Error: already in question" in entry
    assert _facts(store).keys() == stored.keys()


FORTY = "In the labs I mentored about 40 students."


def _ask_forty(run: VaultRun) -> str:
    return run.ask_question(
        "How many students?",
        "note",
        [],
        "conflict",
        [NewValue(fact_id="fact_exp01b1", text=FORTY, quote=FORTY)],
    )


def test_a_question_withdraws_the_same_value_this_run_just_proposed(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    """Live V-008 run: the fact came first, then the question offering it (D52 part D)."""
    run = run_for(note, "other")
    proposed = run.propose_fact("experience", FORTY, quote=FORTY)
    fact_id = proposed.split(":")[0]
    assert fact_id in _facts(store)

    reply = _ask_forty(run)

    assert reply.startswith("q_")
    assert f"withdrew {fact_id}" in reply
    assert fact_id not in _facts(store)
    assert fact_id not in run.result.facts_proposed
    assert _facts(store).keys() == stored.keys()


def test_a_question_never_withdraws_a_fact_from_an_earlier_document(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    earlier = run_for(note, "other").propose_fact("experience", FORTY, quote=FORTY)
    fact_id = earlier.split(":")[0]

    reply = _ask_forty(run_for(note, "other"))

    assert "withdrew" not in reply
    assert fact_id in _facts(store)


CLI = "Dots_and_boxes_CLI is a project named Dots_and_boxes_CLI."
NOTE_EVIDENCE = Evidence(source_type="cv", source_ref="resume.tex", quote="Calculator")


@pytest.fixture
def repo_doc() -> SourceDocument:
    """A repo whose name contains a stored project's name (the live V-008 GitHub miss)."""
    return SourceDocument(
        connector="github", name="Dots_and_boxes_CLI", uri="repo", media_type="text/plain", text=CLI
    )


def test_a_variant_repo_entry_gets_a_pointer_to_the_stored_project(
    run_for: RunFor, repo_doc: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(repo_doc, "other")

    reply = run.propose_entry("project", CLI, quote=CLI)

    assert reply.startswith("Error: this looks like fact_proj03")
    assert "existing_fact_id=fact_proj03" in reply and "ignore_item" in reply
    assert _facts(store).keys() == stored.keys()
    added = run.propose_entry("project", CLI, quote=CLI, existing_fact_id="fact_proj03")
    assert added.startswith("fact_proj03")


def test_a_different_project_can_be_stored_after_the_pointer(
    run_for: RunFor, repo_doc: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(repo_doc, "other")
    run.propose_entry("project", CLI, quote=CLI)

    again = run.propose_entry("project", CLI, quote=CLI)

    assert not again.startswith("Error")
    assert len(_facts(store)) == len(stored) + 1


def test_a_one_word_project_name_gives_no_pointer(
    run_for: RunFor, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    """'Calculator' must not catch 'calculator-mcp-server': only names of 2+ words point."""
    put_fact(
        store, Fact(id="fact_calc", kind="project", text="Calculator", evidence=[NOTE_EVIDENCE])
    )
    text = "calculator-mcp-server is an MCP server for arithmetic."
    doc = SourceDocument(
        connector="github", name="calc", uri="repo2", media_type="text/plain", text=text
    )
    assert not run_for(doc, "other").propose_entry("project", text, quote=text).startswith("Error")


def test_a_restated_bullet_is_refused_with_a_pointer_to_the_stored_one(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    """Code never merges on a fuzzy match (D46); it names the stored bullet instead."""
    restated = "I taught programming fundamentals to matric students."
    document = note.model_copy(update={"text": NOTE + restated + "\n"})
    run = run_for(document, "other")

    refused = run.propose_fact("experience", restated, quote=restated, part_of="fact_exp03")
    added = run.propose_fact(
        "experience", restated, quote=restated, existing_fact_id="fact_exp03b1"
    )

    assert refused.startswith("Error: this looks like fact_exp03b1")
    assert "existing_fact_id=fact_exp03b1" in refused and "ask_question" in refused
    assert added.endswith("(evidence added)")
    assert _facts(store).keys() == stored.keys()


def test_a_different_bullet_under_the_same_entry_is_stored(
    run_for: RunFor, note: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    reply = run_for(note, "other").propose_fact(
        "experience",
        "In the labs I mentored about 40 students.",
        quote="In the labs I mentored about 40 students",
        part_of="fact_exp01",
    )

    assert not reply.startswith("Error")
    assert len(_facts(store)) == len(stored) + 1


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("3.71", "3.71/4.00", True),
        ("CGPA 3.71", "3.71/4.00", True),
        ("3.71/4", "3.71 out of 4.00", True),
        ("3.45/4.00", "3.71/4.00", False),
        ("3.71/4.00", "3.71/5.00", False),
    ],
)
def test_cgpa_is_compared_as_a_number(a: str, b: str, same: bool) -> None:
    assert conflicts.same_cgpa(a, b) is same


def test_transcript_cgpa_adds_evidence_and_asks_nothing(
    run_for: RunFor, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    """A transcript prints "CGPA: 3.71" where the CV says "3.71/4.00" (V-004)."""
    transcript = SourceDocument(
        connector="files",
        name="transcript.pdf",
        uri="transcript.pdf",
        media_type="application/pdf",
        text="BS Computer Science\nCumulative Grade Point Average (CGPA) 3.71",
    )
    run = run_for(transcript, "transcript")

    reply = run.propose_entry(
        "education",
        "BS Computer Science, CGPA 3.71",
        quote="Cumulative Grade Point Average (CGPA) 3.71",
        details={"degree": "BS Computer Science", "cgpa": "3.71"},
        existing_fact_id="fact_edu01",
    )

    assert load_questions(store) == []
    assert run.result.facts_unchanged == ["fact_edu01"], reply
    assert len(_facts(store)["fact_edu01"].evidence) == len(stored["fact_edu01"].evidence) + 1


AL_HADI = "Programming Fundamentals Teacher at Al-Hadi Group of Schools and Academies"
AL_HADI_DETAILS = {"role": "Programming Fundamentals Teacher", "org": "Al-Hadi Group of Schools"}


@pytest.fixture
def note_doc() -> SourceDocument:
    """A note that rewords the stored Al-Hadi job (the duplicate a V-008 run stored)."""
    return SourceDocument(
        connector="files", name="note.md", uri="note.md", media_type="text/markdown", text=AL_HADI
    )


def test_a_reworded_role_at_a_stored_org_gets_a_pointer_once(
    run_for: RunFor, note_doc: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(note_doc, "other")

    reply = run.propose_entry("experience", AL_HADI, quote=AL_HADI, details=AL_HADI_DETAILS)

    assert reply.startswith("Error: this looks like fact_exp03")
    assert "a stored experience at the same organisation" in reply
    assert "existing_fact_id=fact_exp03" in reply and "ask_question" in reply
    assert _facts(store).keys() == stored.keys()
    again = run.propose_entry("experience", AL_HADI, quote=AL_HADI, details=AL_HADI_DETAILS)
    assert not again.startswith("Error")
    assert len(_facts(store)) == len(stored) + 1


def test_existing_fact_id_after_the_org_pointer_adds_evidence(
    run_for: RunFor, note_doc: SourceDocument, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    run = run_for(note_doc, "other")
    run.propose_entry("experience", AL_HADI, quote=AL_HADI, details=AL_HADI_DETAILS)

    reply = run.propose_entry(
        "experience", AL_HADI, quote=AL_HADI, details=AL_HADI_DETAILS, existing_fact_id="fact_exp03"
    )

    assert reply.startswith("fact_exp03")
    assert len(_facts(store)["fact_exp03"].evidence) == len(stored["fact_exp03"].evidence) + 1


def test_a_different_org_gets_no_pointer(
    run_for: RunFor, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    text = "Programming Teacher at Beaconhouse School System"
    doc = SourceDocument(
        connector="files", name="n.md", uri="n.md", media_type="text/markdown", text=text
    )
    details = {"role": "Programming Teacher", "org": "Beaconhouse School System"}
    reply = run_for(doc, "other").propose_entry("experience", text, quote=text, details=details)
    assert not reply.startswith("Error")


def test_two_stored_entries_at_the_org_give_no_pointer(
    run_for: RunFor, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    """PUCIT holds two TA roles: code never guesses which one a third role repeats."""
    text = "Teaching Assistant, Programming Fundamentals at PUCIT"
    doc = SourceDocument(
        connector="files", name="n.md", uri="n.md", media_type="text/markdown", text=text
    )
    details = {"role": "Teaching Assistant, Programming Fundamentals", "org": "PUCIT"}
    reply = run_for(doc, "other").propose_entry("experience", text, quote=text, details=details)
    assert not reply.startswith("Error")


def test_a_reworded_degree_at_a_stored_university_gets_a_pointer(
    run_for: RunFor, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    text = "BS Computer Science at University of the Punjab - PUCIT"
    doc = SourceDocument(
        connector="files", name="n.md", uri="n.md", media_type="text/markdown", text=text
    )
    details = {"degree": "BS Computer Science", "org": "University of the Punjab - PUCIT"}
    reply = run_for(doc, "other").propose_entry("education", text, quote=text, details=details)
    assert reply.startswith("Error: this looks like fact_edu01")
    assert "a stored education at the same organisation" in reply and "degree" in reply


@pytest.mark.parametrize(
    ("kind", "details", "missing"),
    [
        ("experience", {"dates": "Sep 2025"}, "details.org and details.role"),
        ("experience", {"org": "PUCIT"}, "details.org and details.role"),
        ("education", {"org": "PUCIT"}, "details.org and details.degree"),
    ],
)
def test_an_entry_without_org_and_role_is_refused(
    run_for: RunFor,
    store: InMemoryStore,
    stored: dict[str, Fact],
    kind: str,
    details: dict[str, str],
    missing: str,
) -> None:
    """Live V-009 run 2 stored a TA entry with only dates, so no guard could match it."""
    text = "I have been a Teaching Assistant, Data Structures at PUCIT since Sep 2025."
    doc = SourceDocument(
        connector="files", name="n.md", uri="n.md", media_type="text/markdown", text=text
    )

    reply = run_for(doc, "other").propose_entry(kind, text, quote=text, details=details)

    assert reply == f"Error: an {kind} entry needs {missing}."
    assert _facts(store).keys() == stored.keys()


def test_the_full_repeat_files_the_dates_question(
    run_for: RunFor, store: InMemoryStore, stored: dict[str, Fact]
) -> None:
    text = "I have been a Teaching Assistant, Data Structures at PUCIT since Sep 2025."
    doc = SourceDocument(
        connector="files", name="n.md", uri="n.md", media_type="text/markdown", text=text
    )
    details = {"org": "PUCIT", "role": "Teaching Assistant, Data Structures", "dates": "Sep 2025"}

    reply = run_for(doc, "other").propose_entry("experience", text, quote=text, details=details)

    assert reply.startswith("Conflict: fact_exp01")
    assert _facts(store).keys() == stored.keys()
