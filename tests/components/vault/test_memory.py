"""The vault's standing rules and the agent's suggestions (V-002, D46)."""

from collections.abc import Callable

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.memory import (
    AGENTS_FILE,
    MAX_FILE,
    RuleError,
    add_rule,
    decide_suggestion,
    forget_rule,
    list_rules,
    pending_suggestions,
    rules_backend,
)
from hirelight.components.vault.tools import VaultRun
from hirelight.contracts import SourceDocument

RULE = "Do not propose the interests line."


def _file(store: InMemoryStore) -> str:
    """AGENTS.md as the agent's /memories/ route reads it."""
    item = store.get(("default", "memories"), AGENTS_FILE)
    return item.value["content"] if item else ""


def test_add_rule_writes_a_bullet_with_its_origin(store: InMemoryStore) -> None:
    add_rule(RULE, "remember", store=store)

    content = _file(store)
    assert content.startswith(f"- {RULE} <!-- remember 20")
    assert content.endswith("-->\n")
    assert rules_backend(store).read(AGENTS_FILE).error is None
    assert list_rules(store=store) == [RULE]


def test_a_rule_saved_after_a_question_has_the_questions_origin(store: InMemoryStore) -> None:
    add_rule("Do not ask about months.", "questions", store=store)

    assert _file(store).startswith("- Do not ask about months. <!-- questions 20")


@pytest.mark.parametrize(
    ("note", "reason"),
    [
        ("  ", "empty"),
        ("x" * 301, "longer than 300"),
        ("Always use hafiz@example.com as the email.", "email, phone number or CNIC"),
        ("Call 0300-1234567 for details.", "email, phone number or CNIC"),
        ("Use CNIC 35202-1234567-1.", "email, phone number or CNIC"),
        ("do not propose the interests line", "already saved"),
    ],
)
def test_add_rule_refuses(store: InMemoryStore, note: str, reason: str) -> None:
    add_rule(RULE, store=store)

    with pytest.raises(RuleError, match=reason):
        add_rule(note, store=store)
    assert list_rules(store=store) == [RULE]


def test_add_rule_refuses_past_the_file_cap(store: InMemoryStore) -> None:
    number = 0
    with pytest.raises(RuleError, match="memory is full"):
        while True:
            number += 1
            add_rule(f"Rule number {number}: " + "keep it short " * 15, store=store)
    assert len(_file(store)) <= MAX_FILE


def test_list_and_forget_rules(store: InMemoryStore) -> None:
    assert list_rules(store=store) == []
    add_rule(RULE, store=store)
    add_rule("Keep bullet text exactly as written.", "review", store=store)

    assert forget_rule(1, store=store) == RULE
    assert list_rules(store=store) == ["Keep bullet text exactly as written."]
    with pytest.raises(RuleError, match="no rule 5"):
        forget_rule(5, store=store)


def test_suggest_memory_stores_a_pending_suggestion(
    run_for: Callable[..., VaultRun], cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run = run_for(cv_tex)

    reply = run.suggest_memory(RULE, "the interests line is not useful")

    [suggestion] = pending_suggestions(store=store)
    assert reply == f"{suggestion.id}: suggestion saved for the user"
    assert (suggestion.note, suggestion.source_document_id) == (RULE, cv_tex.id)
    assert run.result.memory_suggestions == [suggestion.id]
    assert list_rules(store=store) == []


@pytest.mark.parametrize(
    ("note", "reply"),
    [
        ("Email hafiz@example.com first.", "Error: the rule contains an email"),
        ("x" * 301, "Error: the rule is longer than 300"),
        ("Keep bullets as written.", "Error: that rule is already saved"),
        (RULE, "Already suggested"),
    ],
)
def test_suggest_memory_refuses_and_dedupes(
    run_for: Callable[..., VaultRun],
    cv_tex: SourceDocument,
    store: InMemoryStore,
    note: str,
    reply: str,
) -> None:
    add_rule("Keep bullets as written.", store=store)
    run = run_for(cv_tex)
    run.suggest_memory(RULE, "first time")

    assert run.suggest_memory(note, "again").startswith(reply)
    assert len(pending_suggestions(store=store)) == 1


@pytest.mark.parametrize(
    ("accept", "note", "status", "rules"),
    [
        (True, None, "accepted", [RULE]),
        (True, "Skip the interests line.", "accepted", ["Skip the interests line."]),
        (False, None, "rejected", []),
    ],
    ids=["accept", "edit", "reject"],
)
def test_decide_suggestion(
    run_for: Callable[..., VaultRun],
    cv_tex: SourceDocument,
    store: InMemoryStore,
    accept: bool,
    note: str | None,
    status: str,
    rules: list[str],
) -> None:
    run_for(cv_tex).suggest_memory(RULE, "why")
    [pending] = pending_suggestions(store=store)

    decided = decide_suggestion(pending.id, accept, note, store=store)

    assert decided.status == status
    assert decided.decided_at is not None
    assert pending_suggestions(store=store) == []
    assert list_rules(store=store) == rules


def test_refused_accept_leaves_the_suggestion_pending(
    run_for: Callable[..., VaultRun], cv_tex: SourceDocument, store: InMemoryStore
) -> None:
    run_for(cv_tex).suggest_memory(RULE, "why")
    [pending] = pending_suggestions(store=store)

    with pytest.raises(RuleError, match="email"):
        decide_suggestion(pending.id, True, "Write to hafiz@example.com", store=store)
    assert pending_suggestions(store=store) == [pending]
