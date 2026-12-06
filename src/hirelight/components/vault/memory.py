"""The vault's standing rules (`/memories/AGENTS.md`) and the agent's suggestions (D42, D46).

The agent reads the rules every run but can never write them: only the functions here do,
and only with text the user typed or accepted. A rule is a how-to-work note ("do not
propose the interests line"), never a fact about the user.

AGENTS.md is a Markdown list, one rule per line, with its origin and date in an HTML
comment that deepagents strips before the model sees it:

    - Do not propose the interests line. <!-- remember 2026-12-04 -->
"""

import re
from typing import Literal

from deepagents.backends import StoreBackend
from langgraph.store.base import BaseStore

from hirelight.components.vault.store import resolve_store
from hirelight.components.vault.text import same_text
from hirelight.contracts import MemorySuggestion, utc_now
from hirelight.log import mask_pii

MEMORY_SOURCE = "/memories/AGENTS.md"  # the path the agent's memory middleware loads
AGENTS_FILE = "/AGENTS.md"  # the same file inside the /memories/ route (the prefix is stripped)
MEMORIES = "memories"
SUGGESTIONS = "memory_suggestions"
MAX_NOTE = 300
MAX_FILE = 4_000  # characters, resent on every model turn (about 1K tokens)

Origin = Literal["ingest", "review", "remember", "questions"]
_COMMENT = re.compile(r"\s*<!--.*?-->")


class RuleError(ValueError):
    """A rule that cannot be saved; the message says why."""


def rules_backend(store: BaseStore, user_id: str = "default") -> StoreBackend:
    """The agent's `/memories/` storage, opened outside a graph.

    The agent's route builds the same namespace from its run context; this factory
    ignores the runtime, because there is none outside a graph.
    """
    return StoreBackend(store=store, namespace=lambda _runtime: (user_id, MEMORIES))


def check_note(note: str, rules: list[str]) -> str | None:
    """Why `note` cannot become a rule, or `None` if it can."""
    note = note.strip()
    if not note:
        return "the rule is empty"
    if len(note) > MAX_NOTE:
        return f"the rule is longer than {MAX_NOTE} characters"
    if mask_pii(note) != note:
        return "the rule contains an email, phone number or CNIC; rules are not facts"
    if any(same_text(note, rule) for rule in rules):
        return "that rule is already saved"
    return None


# --- Rules ---


def _read(store: BaseStore, user_id: str) -> str:
    [response] = rules_backend(store, user_id).download_files([AGENTS_FILE])
    return response.content.decode("utf-8") if response.content else ""


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("- ")]


def list_rules(*, user_id: str = "default", store: BaseStore | None = None) -> list[str]:
    """The saved rules, in order, without their origin comments."""
    text = _read(resolve_store(store), user_id)
    return [_COMMENT.sub("", line[2:]).strip() for line in _lines(text)]


def add_rule(
    note: str,
    origin: Origin = "remember",
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> str:
    """Save a rule the user typed or accepted; return it. Raises `RuleError` with the reason."""
    store = resolve_store(store)
    note = " ".join(note.split())
    problem = check_note(note, list_rules(user_id=user_id, store=store))
    if problem:
        raise RuleError(problem)
    line = f"- {note} <!-- {origin} {utc_now().date().isoformat()} -->"
    lines = [*_lines(_read(store, user_id)), line]
    text = "\n".join(lines) + "\n"
    if len(text) > MAX_FILE:
        raise RuleError("memory is full; remove a rule with vault forget")
    rules_backend(store, user_id).write(AGENTS_FILE, text)
    return note


def forget_rule(number: int, *, user_id: str = "default", store: BaseStore | None = None) -> str:
    """Remove rule `number` (counted from 1, as `vault memory` lists them); return it."""
    store = resolve_store(store)
    lines = _lines(_read(store, user_id))
    if not 1 <= number <= len(lines):
        raise RuleError(f"there is no rule {number}")
    removed = lines.pop(number - 1)
    rules_backend(store, user_id).write(AGENTS_FILE, "".join(f"{line}\n" for line in lines))
    return _COMMENT.sub("", removed[2:]).strip()


# --- Suggestions from the agent ---


def put_suggestion(
    store: BaseStore, suggestion: MemorySuggestion, user_id: str = "default"
) -> None:
    """Store or replace a suggestion."""
    store.put((user_id, SUGGESTIONS), suggestion.id, suggestion.model_dump(mode="json"))


def pending_suggestions(
    *, user_id: str = "default", store: BaseStore | None = None
) -> list[MemorySuggestion]:
    """Suggestions waiting for the user, oldest first."""
    items = resolve_store(store).search(
        (user_id, SUGGESTIONS), filter={"status": "pending"}, limit=1_000
    )
    suggestions = [MemorySuggestion.model_validate(item.value) for item in items]
    return sorted(suggestions, key=lambda s: s.created_at)


def decide_suggestion(
    suggestion_id: str,
    accept: bool,
    note: str | None = None,
    origin: Origin = "ingest",
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> MemorySuggestion:
    """Accept (optionally with the user's edited `note`) or reject a pending suggestion.

    Accepting saves the rule first; if `add_rule` refuses, the suggestion stays pending
    and the `RuleError` propagates.
    """
    store = resolve_store(store)
    item = store.get((user_id, SUGGESTIONS), suggestion_id)
    if item is None:
        raise RuleError(f"unknown suggestion {suggestion_id}")
    suggestion = MemorySuggestion.model_validate(item.value)
    if suggestion.status != "pending":
        raise RuleError(f"suggestion {suggestion_id} is already {suggestion.status}")
    if accept:
        add_rule(note or suggestion.note, origin, user_id=user_id, store=store)
    decided = suggestion.model_copy(
        update={"status": "accepted" if accept else "rejected", "decided_at": utc_now()}
    )
    put_suggestion(store, decided, user_id)
    return decided
