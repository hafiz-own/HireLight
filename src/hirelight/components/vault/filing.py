"""Proposals filed by other components, e.g. "I also know Docker" told to the Tailor (V-007).

Plain Python, no model. The vault stays the only writer of facts (CLAUDE.md rule 3): a
filed fact is always `proposed`, carries the user's own words as evidence, and goes
through the same duplicate and conflict rules as the agent's proposals (D45, D47).
"""

from pathlib import Path

from langgraph.store.base import BaseStore

from hirelight.components.vault import conflicts
from hirelight.components.vault.lock import vault_lock
from hirelight.components.vault.store import open_vault_store
from hirelight.components.vault.tools import ENTRY_KINDS, FACT_KINDS, same_fact
from hirelight.config import StorageSettings
from hirelight.contracts import Evidence, Fact, FactKind, QuestionOption, VaultQuestion, utc_now
from hirelight.storage import load_facts, load_questions, put_fact, put_question

# A component waits this long for a vault run to finish before giving up.
FILE_WAIT_SECONDS = 5.0


class ProposalError(ValueError):
    """A filed proposal that cannot be accepted. Nothing was stored."""


def file_proposal(
    component: str,
    kind: FactKind,
    text: str,
    user_words: str,
    *,
    details: dict[str, str] | None = None,
    part_of: str | None = None,
    user_id: str = "default",
    store: BaseStore | None = None,
    data_dir: Path | None = None,
) -> Fact | VaultQuestion:
    """File a fact the user told `component`, for the user to confirm in `vault review`.

    `user_words` is what the user typed; it becomes the evidence. Returns the new proposed
    fact; or the stored fact with the evidence added, when it says the same; or the conflict
    question opened, when it repeats a stored entry with a different detail. Raises
    `ProposalError` for a bad proposal and `VaultBusy` when a vault run holds the lock for
    longer than `FILE_WAIT_SECONDS`.
    """
    component, text, user_words = component.strip(), text.strip(), user_words.strip()
    _check(component, kind, text, user_words)
    data_dir = data_dir or StorageSettings().hirelight_data_dir
    store = store or open_vault_store(data_dir / "hirelight.db")
    evidence = Evidence(source_type="user", source_ref=component, quote=user_words)
    with vault_lock(data_dir, wait=FILE_WAIT_SECONDS):
        live = {f.id: f for f in load_facts(store, user_id) if f.status != "rejected"}
        if part_of is not None and part_of not in live:
            raise ProposalError(f"part_of {part_of} is not a stored fact that is not rejected")
        details = dict(details or {})
        if kind in ENTRY_KINDS and part_of is None:
            question = conflict_question(store, user_id, kind, text, details, evidence, live)
            if question is not None:
                return question
        same = same_fact(live.values(), kind, text, part_of)
        if same is not None:
            return add_evidence(store, user_id, same, evidence)
        fact = Fact(
            kind=kind,
            text=text,
            details=details,
            part_of=part_of,
            evidence=[evidence],
            status="proposed",
            proposed_by=component,
        )
        put_fact(store, fact, user_id)
        return fact


def _check(component: str, kind: str, text: str, user_words: str) -> None:
    if not component or component == "vault":
        raise ProposalError("component must name the filing component, not 'vault'")
    if kind not in FACT_KINDS:
        raise ProposalError(f"kind must be one of {', '.join(FACT_KINDS)}")
    if not text:
        raise ProposalError("text is empty")
    if not user_words:
        raise ProposalError("user_words is empty: a filed fact needs the user's own words")


def add_evidence(store: BaseStore, user_id: str, fact: Fact, evidence: Evidence) -> Fact:
    """The same statement again: one fact, more evidence; status, text and details stay."""
    if evidence in fact.evidence:
        return fact
    fact = fact.model_copy(update={"evidence": [*fact.evidence, evidence], "updated_at": utc_now()})
    put_fact(store, fact, user_id)
    return fact


def conflict_question(
    store: BaseStore,
    user_id: str,
    kind: str,
    text: str,
    details: dict[str, str],
    evidence: Evidence,
    live: dict[str, Fact],
    source: str | None = None,
) -> VaultQuestion | None:
    """A question per detail this entry gives differently from the stored one (D47).

    `source` names a file the entry came from (an import, D53); by default the entry was
    told to the component in `evidence.source_ref`. Returns the first question (an earlier
    repeat counts), or `None` when nothing clashes.
    """
    said, context = f"{evidence.source_ref} was told", f"Told to {evidence.source_ref}"
    if source is not None:
        said, context = f"{source} says", f"In {source}"
    stored = conflicts.same_entry(kind, text, details, live.values())
    if stored is None:
        return None
    known = load_questions(store, user_id)
    filed = []
    for name, old, new in conflicts.differing(kind, stored.details, details):
        question = VaultQuestion(
            kind="conflict",
            question=f'The {name} differ: stored "{old}", {said} "{new}". Which is right?',
            context=f"{context}: {evidence.quote}",
            related_fact_ids=[stored.id],
            field=name,
            options=[
                conflicts.keep_option(stored),
                QuestionOption(
                    label=f"{text} (from {source or evidence.source_ref})",
                    fact_id=stored.id,
                    text=text,
                    details={**stored.details, name: new},
                    evidence=evidence,
                ),
            ],
        )
        repeat = conflicts.repeat_of(question, known)
        if repeat is None:
            put_question(store, question, user_id)
            known.append(question)
        filed.append(repeat or question)
    return filed[0] if filed else None
