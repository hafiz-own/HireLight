"""The interactive side of `vault questions`: prompts only (V-003, D47).

Every decision is applied by `questions.py`, `review.py` or `memory.py`; this module asks
and shows. After each answer or dismissal it offers to save a rule (default no).
"""

from dataclasses import dataclass
from typing import get_args

import typer
from langgraph.store.base import BaseStore

from hirelight import approvals
from hirelight.components.vault import questions, review
from hirelight.components.vault.conflicts import is_stale
from hirelight.components.vault.tools import ENTRY_KINDS
from hirelight.components.vault.walk import ask, edit_form, reason_prompt, save_rule
from hirelight.contracts import Fact, FactKind, VaultQuestion
from hirelight.storage import load_facts


class _Quit(Exception):
    """The user pressed q: stop; what was decided is already stored."""


@dataclass
class QuestionCounts:
    """What one `vault questions` session did, for the closing line."""

    answered: int = 0
    dismissed: int = 0
    left: int = 0
    rules: int = 0

    def line(self) -> str:
        """The closing line."""
        return (
            f"answered {self.answered}, dismissed {self.dismissed}, left {self.left}, "
            f"rules saved {self.rules}"
        )


def block(question: VaultQuestion, facts: dict[str, Fact]) -> str:
    """A question as `vault questions` shows it: header, text, context, numbered options."""
    header = " | ".join(
        part
        for part in (
            question.id,
            question.kind,
            question.field,
            ", ".join(question.related_fact_ids),
        )
        if part
    )
    stale = " (fact changed since asked)" if is_stale(question, facts) else ""
    lines = [header + stale, question.question, f"  context: {question.context}"]
    lines += [f"  {n}. {option.label}" for n, option in enumerate(question.options, start=1)]
    return "\n".join(lines)


class QuestionWalk:
    """One `vault questions` session over one user's open questions."""

    def __init__(self, store: BaseStore, user_id: str = "default") -> None:
        self.store = store
        self.user_id = user_id
        self.counts = QuestionCounts()

    def _kw(self) -> dict[str, object]:
        return {"user_id": self.user_id, "store": self.store}

    def _facts(self) -> dict[str, Fact]:
        return {fact.id: fact for fact in load_facts(self.store, self.user_id)}

    def run(self) -> QuestionCounts:
        """Each open question, oldest first."""
        try:
            for question in questions.open_questions(**self._kw()):
                self._one(question)
        except _Quit:
            pass
        self.counts.left = questions.open_count(**self._kw())
        return self.counts

    def _one(self, question: VaultQuestion) -> None:
        # shortcut: options are picked with one key, so at most 9; agents file 2 or 3.
        numbers = "".join(str(n) for n in range(1, min(len(question.options), 9) + 1))
        menu = (f"[1-{numbers[-1]}] pick, " if numbers else "") + (
            "[t]ype an answer, [d]ismiss, [s]kip, [q]uit"
        )
        while True:
            facts = self._facts()
            typer.echo("\n" + block(question, facts))
            choice = ask(menu, numbers + "tdsq")
            if choice.isdigit():
                try:
                    questions.answer(question.id, option=int(choice) - 1, **self._kw())
                except questions.QuestionError as error:
                    typer.echo(f"Not saved: {error}.")
                    continue
                self.counts.answered += 1
                self._offer_rule(None, question)
                return
            if choice == "t":
                text = typer.prompt("Your answer").strip()
                if not text:
                    continue
                questions.answer(question.id, text=text, **self._kw())
                self.counts.answered += 1
                self._use_answer(question, text, facts)
                self._offer_rule(None, question)
                return
            if choice == "d":
                reason = reason_prompt()
                questions.dismiss(question.id, reason, **self._kw())
                self.counts.dismissed += 1
                self._offer_rule(reason or None, question)
                return
            if choice == "s":
                return
            raise _Quit

    def _use_answer(self, question: VaultQuestion, text: str, facts: dict[str, Fact]) -> None:
        """Edit the related fact with the answer in view, add it as a new fact, or keep it."""
        live = [facts[i] for i in question.related_fact_ids if i in facts]
        fact = next((f for f in live if f.status != "rejected"), None)
        menu = (
            f"[e]dit {fact.id}, " if fact else ""
        ) + "[a]dd as a new fact, [k]eep as an answer only"
        choice = ask(menu, ("e" if fact else "") + "ak")
        if choice == "e" and fact is not None:
            edits = edit_form(fact, note=text)
            if edits is None:
                typer.echo("Nothing changed.")
                return
            try:
                review.edit(fact.id, edits, **self._kw())
            except review.ReviewError as error:
                typer.echo(f"Not saved: {error}.")
        elif choice == "a":
            self._add(text, fact, question.id)

    def _add(self, text: str, related: Fact | None, question_id: str) -> None:
        kinds = get_args(FactKind)
        while (
            kind := typer.prompt("Kind", default=related.kind if related else "other")
        ) not in kinds:
            typer.echo(f"Kind must be one of {', '.join(kinds)}.")
        parent = None
        if kind in ENTRY_KINDS:
            default = ""
            if related is not None and related.kind == kind:
                default = related.part_of or related.id
            parent = (
                typer.prompt("Entry id (empty for a new entry)", default=default).strip() or None
            )
        try:
            fact = questions.add_user_fact(
                kind,
                text,
                part_of=parent,
                question_id=question_id,
                **self._kw(),  # type: ignore[arg-type]
            )
        except questions.QuestionError as error:
            typer.echo(f"Not saved: {error}.")
            return
        typer.echo(f"{fact.id} | {fact.status} | {fact.text}")

    def _offer_rule(self, draft: str | None, question: VaultQuestion) -> None:
        """Save a rule for future ingests? Enter means no; a dismiss reason is the draft."""
        choice = (
            typer.prompt("Save a rule for future ingests? [y/N/e]", default="n", show_default=False)
            .strip()
            .lower()
        )
        if choice not in ("y", "e"):
            return
        note = (
            draft if choice == "y" and draft else _rule_from_editor(draft or "", question.question)
        )
        if note and save_rule(note, "questions", self.store, self.user_id):
            self.counts.rules += 1


def _rule_from_editor(draft: str, question: str) -> str | None:
    """The rule written in `$EDITOR`, with the question shown as a `#` line."""
    saved = approvals.edit_text(f"{draft}\n# {question}\n")
    lines = [line for line in (saved or "").splitlines() if not line.startswith("#")]
    return " ".join(" ".join(lines).split()) or None
