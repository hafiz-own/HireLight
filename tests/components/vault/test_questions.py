"""Answering vault questions: options set facts, typed answers and dismissals do not (V-003)."""

from datetime import timedelta

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault import review
from hirelight.components.vault.conflicts import is_stale, keep_option
from hirelight.components.vault.questions import (
    QuestionError,
    add_user_fact,
    answer,
    dismiss,
    open_questions,
)
from hirelight.contracts import Evidence, Fact, QuestionOption, VaultQuestion, utc_now
from hirelight.storage import load_facts, put_fact, put_question

CV = Evidence(source_type="cv", source_ref="resume.tex", location="line 140", quote="Jan 2026")
NOTE = Evidence(source_type="file", source_ref="notes.md", location="line 2", quote="Sep 2025")
OLD = "TA, Data Structures at PUCIT, Jan 2026 - Present"
NEW = "TA, Data Structures at PUCIT, Sep 2025 - Present"


@pytest.fixture
def entry(store: InMemoryStore) -> Fact:
    """A confirmed experience entry from the CV."""
    fact = Fact(
        kind="experience",
        text=OLD,
        details={"org": "PUCIT", "dates": "Jan 2026 - Present"},
        evidence=[CV],
        status="confirmed",
    )
    put_fact(store, fact)
    return fact


@pytest.fixture
def conflict(store: InMemoryStore, entry: Fact) -> VaultQuestion:
    """An open dates conflict about `entry`, as the guard files it."""
    question = VaultQuestion(
        kind="conflict",
        question="Which dates?",
        context="notes.md, line 2",
        related_fact_ids=[entry.id],
        field="dates",
        options=[
            keep_option(entry),
            QuestionOption(
                label=f"{NEW} (notes.md, line 2)",
                fact_id=entry.id,
                text=NEW,
                details={"org": "PUCIT", "dates": "Sep 2025 - Present"},
                evidence=NOTE,
            ),
        ],
    )
    put_question(store, question)
    return question


def _fact(store: InMemoryStore, fact_id: str) -> Fact:
    return next(f for f in load_facts(store) if f.id == fact_id)


def test_open_questions_are_open_only_oldest_first(
    store: InMemoryStore, conflict: VaultQuestion
) -> None:
    older = VaultQuestion(
        question="Team project?", context="x", created_at=utc_now() - timedelta(days=1)
    )
    put_question(store, older)
    dismiss(older.id, store=store)
    oldest = VaultQuestion(
        question="Which year?", context="x", created_at=utc_now() - timedelta(days=2)
    )
    put_question(store, oldest)

    assert [q.id for q in open_questions(store=store)] == [oldest.id, conflict.id]


def test_picking_the_new_value_sets_the_fact(
    store: InMemoryStore, entry: Fact, conflict: VaultQuestion
) -> None:
    answered = answer(conflict.id, option=1, store=store)

    fact = _fact(store, entry.id)
    assert (fact.text, fact.details["dates"], fact.status) == (
        NEW,
        "Sep 2025 - Present",
        "confirmed",
    )
    assert fact.original_text == OLD
    assert fact.evidence == [CV, review.EDITED, NOTE]
    assert (answered.status, answered.chosen_option) == ("answered", 1)
    assert answered.answer == conflict.options[1].label
    assert open_questions(store=store) == []


def test_a_proposed_fact_stays_proposed(
    store: InMemoryStore, conflict: VaultQuestion, entry: Fact
) -> None:
    put_fact(store, entry.model_copy(update={"status": "proposed"}))
    put_question(
        store,
        conflict.model_copy(
            update={"options": [keep_option(_fact(store, entry.id)), conflict.options[1]]}
        ),
    )

    answer(conflict.id, option=1, store=store)

    assert _fact(store, entry.id).status == "proposed"


def test_keeping_the_stored_value_changes_no_fact(
    store: InMemoryStore, entry: Fact, conflict: VaultQuestion
) -> None:
    answered = answer(conflict.id, option=0, store=store)

    assert _fact(store, entry.id) == entry
    assert answered.chosen_option == 0


def test_typed_answer_and_dismiss_change_no_fact(
    store: InMemoryStore, entry: Fact, conflict: VaultQuestion
) -> None:
    other = VaultQuestion(question="Team project?", context="x", related_fact_ids=[entry.id])
    put_question(store, other)

    typed = answer(conflict.id, text="  Started in Sep 2025 as a volunteer.  ", store=store)
    dismissed = dismiss(other.id, "stop asking", store=store)

    assert _fact(store, entry.id) == entry
    assert (typed.status, typed.answer, typed.chosen_option) == (
        "answered",
        "Started in Sep 2025 as a volunteer.",
        None,
    )
    assert (dismissed.status, dismissed.dismiss_reason) == ("dismissed", "stop asking")


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"option": 2}, "no option 3"),
        ({"option": 0, "text": "both"}, "either"),
        ({}, "either"),
        ({"text": "  "}, "empty"),
    ],
)
def test_answer_refusals(
    store: InMemoryStore, conflict: VaultQuestion, kwargs: dict, message: str
) -> None:
    with pytest.raises(QuestionError, match=message):
        answer(conflict.id, store=store, **kwargs)

    assert open_questions(store=store) == [conflict]


def test_refused_unknown_closed_and_optionless(
    store: InMemoryStore, conflict: VaultQuestion
) -> None:
    ambiguity = VaultQuestion(question="Team project?", context="x")
    put_question(store, ambiguity)
    dismiss(conflict.id, store=store)

    with pytest.raises(QuestionError, match="unknown"):
        answer("q_nope", text="x", store=store)
    with pytest.raises(QuestionError, match="already dismissed"):
        answer(conflict.id, option=0, store=store)
    with pytest.raises(QuestionError, match="no options"):
        answer(ambiguity.id, option=0, store=store)


@pytest.mark.parametrize("change", ["edit", "reject"])
def test_a_stale_question_refuses_the_new_value(
    store: InMemoryStore, entry: Fact, conflict: VaultQuestion, change: str
) -> None:
    if change == "edit":
        review.edit(entry.id, review.FactEdit(text="TA at PUCIT since 2025"), store=store)
    else:
        review.reject(entry.id, store=store)
    before = _fact(store, entry.id)

    assert is_stale(conflict, {f.id: f for f in load_facts(store)})
    with pytest.raises(QuestionError, match="changed since"):
        answer(conflict.id, option=1, store=store)
    assert _fact(store, entry.id) == before
    assert answer(conflict.id, text="It was Sep 2025.", store=store).status == "answered"


def test_a_stale_question_can_be_dismissed(
    store: InMemoryStore, entry: Fact, conflict: VaultQuestion
) -> None:
    review.reject(entry.id, store=store)

    assert dismiss(conflict.id, store=store).status == "dismissed"


def test_add_user_fact_is_confirmed_with_user_evidence(store: InMemoryStore, entry: Fact) -> None:
    fact = add_user_fact(
        "experience", "Ran weekly lab quizzes.", part_of=entry.id, question_id="q_1", store=store
    )

    assert (fact.status, fact.part_of) == ("confirmed", entry.id)
    assert fact.evidence == [
        Evidence(
            source_type="user",
            source_ref="vault questions",
            location="q_1",
            quote="Ran weekly lab quizzes.",
        )
    ]
    assert _fact(store, fact.id) == fact
    assert add_user_fact("other", "I play chess.", store=store).status == "confirmed"


def test_add_user_fact_under_a_proposed_entry_is_proposed(
    store: InMemoryStore, entry: Fact
) -> None:
    put_fact(store, entry.model_copy(update={"status": "proposed"}))

    assert (
        add_user_fact("experience", "Graded labs.", part_of=entry.id, store=store).status
        == "proposed"
    )


@pytest.mark.parametrize("problem", ["rejected", "other kind", "unknown"])
def test_add_user_fact_refuses_a_bad_parent(
    store: InMemoryStore, entry: Fact, problem: str
) -> None:
    parent = entry.id
    kind = "experience"
    if problem == "rejected":
        put_fact(store, entry.model_copy(update={"status": "rejected"}))
    elif problem == "other kind":
        kind = "project"
    else:
        parent = "fact_nope"

    with pytest.raises(QuestionError, match="not a live"):
        add_user_fact(kind, "Graded labs.", part_of=parent, store=store)  # type: ignore[arg-type]


def test_a_v1_question_is_listed_and_answered_by_text(store: InMemoryStore) -> None:
    raw = {
        "schema_version": 1,
        "id": "q_old",
        "question": "Which months?",
        "context": "CV line 151",
        "related_fact_ids": [],
        "source_document_id": None,
        "status": "open",
        "answer": None,
        "created_at": "2026-12-04T00:00:00Z",
        "answered_at": None,
    }
    store.put(("default", "questions"), "q_old", raw)

    [question] = open_questions(store=store)
    assert question.kind == "ambiguity"
    assert answer("q_old", text="Mar to Dec", store=store).answer == "Mar to Dec"
