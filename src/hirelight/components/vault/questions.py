"""Answering the vault's questions: the user picks, types or dismisses (V-003, D47).

Plain Python, no model: a picked option sets the fact to the value the user chose, and a
typed answer changes a fact only through a separate user step (`review.edit` or
`add_user_fact`), so nothing is ever drafted for the user.
"""

from langgraph.store.base import BaseStore

from hirelight.components.vault import review
from hirelight.components.vault.conflicts import is_stale
from hirelight.components.vault.store import resolve_store
from hirelight.components.vault.tools import ENTRY_KINDS
from hirelight.contracts import Evidence, Fact, FactKind, VaultQuestion, utc_now
from hirelight.storage import load_facts, load_questions, put_fact, put_question


class QuestionError(ValueError):
    """An answer that cannot be applied as asked. Nothing was changed."""


def open_questions(
    *, user_id: str = "default", store: BaseStore | None = None
) -> list[VaultQuestion]:
    """Questions waiting for the user, oldest first."""
    return load_questions(resolve_store(store), user_id, status="open")


def open_count(*, user_id: str = "default", store: BaseStore | None = None) -> int:
    """How many questions wait for the user."""
    return len(open_questions(user_id=user_id, store=store))


def answer(
    question_id: str,
    *,
    option: int | None = None,
    text: str | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> VaultQuestion:
    """Answer an open question with one of its options (counted from 0) or typed text.

    Option 0 keeps the stored fact. Another option sets the fact's text and details to
    that option's, keeping the document's first wording in `original_text`, and adds the
    option's evidence; the fact keeps its status. A typed answer changes no fact.
    """
    store = resolve_store(store)
    question = _open(store, user_id, question_id)
    if text is not None and option is None:
        if not text.strip():
            raise QuestionError("the answer is empty")
        return _save(store, user_id, question, status="answered", answer=text.strip())
    if option is None or text is not None:
        raise QuestionError("give either an option or a text answer")
    if not question.options:
        raise QuestionError("this question has no options; type an answer")
    if not 0 <= option < len(question.options):
        raise QuestionError(f"there is no option {option + 1}")
    chosen = question.options[option]
    if option:
        facts = {fact.id: fact for fact in load_facts(store, user_id)}
        if is_stale(question, facts):
            raise QuestionError("the fact changed since this was asked; type an answer or dismiss")
        _apply(store, user_id, chosen.fact_id, chosen.text, chosen.details, chosen.evidence)
    return _save(
        store, user_id, question, status="answered", answer=chosen.label, chosen_option=option
    )


def dismiss(
    question_id: str,
    reason: str | None = None,
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> VaultQuestion:
    """Close an open question without an answer; no fact changes."""
    store = resolve_store(store)
    question = _open(store, user_id, question_id)
    return _save(
        store, user_id, question, status="dismissed", dismiss_reason=(reason or "").strip() or None
    )


def add_user_fact(
    kind: FactKind,
    text: str,
    *,
    part_of: str | None = None,
    question_id: str | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> Fact:
    """Store a fact in the user's own words, confirmed (PV-3).

    A bullet under an entry that is not confirmed yet is stored proposed, so no confirmed
    fact hangs under an unconfirmed one (V-002).
    """
    store = resolve_store(store)
    text = text.strip()
    if not text:
        raise QuestionError("the fact is empty")
    status = "confirmed"
    if part_of is not None:
        parent = next((f for f in load_facts(store, user_id) if f.id == part_of), None)
        if (
            parent is None
            or parent.status == "rejected"
            or parent.part_of is not None
            or parent.kind != kind
            or kind not in ENTRY_KINDS
        ):
            raise QuestionError(f"{part_of} is not a live {kind} entry")
        status = "confirmed" if parent.status == "confirmed" else "proposed"
    fact = Fact(
        kind=kind,
        text=text,
        part_of=part_of,
        status=status,
        evidence=[
            Evidence(
                source_type="user", source_ref="vault questions", location=question_id, quote=text
            )
        ],
    )
    put_fact(store, fact, user_id)
    return fact


def _open(store: BaseStore, user_id: str, question_id: str) -> VaultQuestion:
    question = next((q for q in load_questions(store, user_id) if q.id == question_id), None)
    if question is None:
        raise QuestionError(f"unknown question {question_id}")
    if question.status != "open":
        raise QuestionError(f"{question_id} is already {question.status}")
    return question


def _save(
    store: BaseStore, user_id: str, question: VaultQuestion, **update: object
) -> VaultQuestion:
    """Store the decided question; validation checks the fields match the new status."""
    saved = VaultQuestion.model_validate(
        {**question.model_dump(), **update, "answered_at": utc_now()}
    )
    put_question(store, saved, user_id)
    return saved


def _apply(
    store: BaseStore,
    user_id: str,
    fact_id: str,
    text: str,
    details: dict[str, str],
    evidence: Evidence | None,
) -> None:
    """Set the fact as the user chose, through review's edit, then add the option's source."""
    review.edit(fact_id, review.FactEdit(text=text, details=details), user_id=user_id, store=store)
    fact = next(f for f in load_facts(store, user_id) if f.id == fact_id)
    if evidence is not None and evidence not in fact.evidence:
        updated = fact.model_copy(
            update={"evidence": [*fact.evidence, evidence], "updated_at": utc_now()}
        )
        put_fact(store, updated, user_id)
