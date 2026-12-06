"""The interactive side of `vault review` and `vault ingest`: prompts only.

Every decision is applied by `review.py` or `memory.py`; this module asks and shows.
"""

from dataclasses import dataclass

import typer
from langgraph.store.base import BaseStore

from hirelight import approvals
from hirelight.components.vault import memory, review
from hirelight.components.vault.text import SIMILAR, similarity
from hirelight.components.vault.tools import ENTRY_KINDS
from hirelight.contracts import Fact, MemorySuggestion
from hirelight.storage import load_facts


class _Quit(Exception):
    """The user pressed q: stop the walk; what was decided is already stored."""


@dataclass
class Counts:
    """What one review did, for the closing line."""

    confirmed: int = 0
    edited: int = 0
    rejected: int = 0
    left: int = 0
    rules: int = 0

    def line(self) -> str:
        return (
            f"confirmed {self.confirmed}, edited {self.edited}, rejected {self.rejected}, "
            f"left {self.left}, rules saved {self.rules}"
        )


def ask(prompt: str, choices: str) -> str:
    """Ask until the answer is one of the single-letter `choices`."""
    while True:
        answer = typer.prompt(prompt).strip().lower()
        if len(answer) == 1 and answer in choices:
            return answer


def edit_form(fact: Fact, note: str | None = None) -> review.FactEdit | None:
    """Edit a fact in `$EDITOR`: the text on the first line, then `key: value` details.

    `note` (the user's answer to a question) is shown as a `#` line, and `#` lines are
    dropped. Returns `None` when the editor fails, the form cannot be read, or nothing changed.
    """
    form = fact.text + "\n" + "".join(f"{key}: {value}\n" for key, value in fact.details.items())
    if note:
        form += f"# your answer: {note}\n"
    saved = approvals.edit_text(form)
    lines = [
        line for line in (saved or "").splitlines() if line.strip() and not line.startswith("#")
    ]
    if not lines:
        return None
    details = {}
    for line in lines[1:]:
        key, colon, value = line.partition(":")
        if not colon or not key.strip():
            return None
        details[key.strip()] = value.strip()
    text = lines[0].strip()
    if text == fact.text and details == fact.details:
        return None
    return review.FactEdit(text=text, details=details)


def _where(fact: Fact) -> str:
    evidence = fact.evidence[0]
    place = f", {evidence.location}" if evidence.location else ""
    return f"[{evidence.source_type}: {evidence.source_ref}{place}]"


class Walk:
    """One `vault review` session over one user's facts."""

    def __init__(self, store: BaseStore, user_id: str = "default") -> None:
        self.store = store
        self.user_id = user_id
        self.counts = Counts()

    # --- data ---

    def _facts(self) -> dict[str, Fact]:
        return {fact.id: fact for fact in load_facts(self.store, self.user_id)}

    def _proposed_bullets(self, entry_id: str) -> list[Fact]:
        return [
            f for f in self._facts().values() if f.part_of == entry_id and f.status == "proposed"
        ]

    def _kw(self) -> dict[str, object]:
        return {"user_id": self.user_id, "store": self.store}

    # --- the walk ---

    def run(self) -> Counts:
        """Orphans, entries, skills, other facts, then memory suggestions."""
        try:
            for orphan in review.orphans(**self._kw()):
                self._orphan(orphan)
            for entry in [f for f in self._facts().values() if self._is_entry(f)]:
                if entry.status == "proposed" or self._proposed_bullets(entry.id):
                    self._entry(entry.id)
            self._skills()
            for fact in self._others():
                self._single(fact.id)
            self.counts.rules += decide_suggestions(
                memory.pending_suggestions(**self._kw()), "review", self.store, self.user_id
            )
        except _Quit:
            pass
        self.counts.left = len(review.pending_facts(**self._kw()))
        return self.counts

    @staticmethod
    def _is_entry(fact: Fact) -> bool:
        return fact.part_of is None and fact.kind in ENTRY_KINDS and fact.status != "rejected"

    def _others(self) -> list[Fact]:
        return [
            f
            for f in self._facts().values()
            if f.status == "proposed"
            and f.part_of is None
            and f.kind not in (*ENTRY_KINDS, "skill")
        ]

    # --- one entry ---

    def _show_entry(self, entry: Fact) -> list[Fact]:
        bullets = self._proposed_bullets(entry.id)
        typer.echo(f"\n{entry.id} | {entry.kind} | {entry.status}{_origin(entry)}")
        typer.echo(f"{entry.text}   {_where(entry)}")
        for number, bullet in enumerate(bullets, start=1):
            typer.echo(f"  {number}. {bullet.id}  {bullet.text}")
        return bullets

    def _entry(self, entry_id: str) -> None:
        while True:
            entry = self._facts()[entry_id]
            if entry.status == "rejected":
                return
            bullets = self._show_entry(entry)
            choice = ask(
                "[c]onfirm all, [o]ne by one, [e]dit entry, [r]eject, [d]uplicate of, "
                "[s]kip, [q]uit",
                "coerdsq",
            )
            if choice == "c":
                self._confirm(entry)
                for bullet in bullets:
                    self._confirm(bullet)
                return
            if choice == "o":
                self._one_by_one([entry, *bullets])
                return
            if choice == "e":
                self._edit(entry)
            elif choice == "r":
                if self._reject_entry(entry):
                    return
            elif choice == "d":
                if self._duplicate(entry):
                    return
            elif choice == "s":
                return
            else:
                raise _Quit

    def _one_by_one(self, facts: list[Fact]) -> None:
        for fact in facts:
            if fact.status == "proposed":
                self._single(fact.id)

    def _single(self, fact_id: str) -> None:
        """c / e / r / s / q for one fact; a bullet is refused before its entry."""
        while True:
            fact = self._facts()[fact_id]
            typer.echo(f"\n{fact.id} | {fact.kind} | {fact.status}{_origin(fact)}")
            typer.echo(f"{fact.text}   {_where(fact)}")
            choice = ask("[c]onfirm, [e]dit, [r]eject, [s]kip, [q]uit", "cersq")
            if choice == "c":
                if self._confirm(fact):
                    return
            elif choice == "e":
                self._edit(fact)
            elif choice == "r":
                if self._is_entry(fact):
                    # An entry's bullets are checked first, as in the entry menu.
                    if self._reject_entry(fact):
                        return
                    continue
                reason = reason_prompt()
                review.reject(fact.id, **self._kw())
                self.counts.rejected += 1
                self._offer_rule(reason)
                return
            elif choice == "s":
                return
            else:
                raise _Quit

    def _confirm(self, fact: Fact) -> bool:
        try:
            review.confirm(fact.id, **self._kw())
        except review.ReviewError as error:
            typer.echo(f"Not confirmed: {error}.")
            return False
        self.counts.confirmed += 1
        return True

    def _edit(self, fact: Fact) -> None:
        edits = edit_form(fact)
        if edits is None:
            typer.echo("Nothing changed.")
            return
        try:
            review.edit(fact.id, edits, **self._kw())
        except review.ReviewError as error:
            typer.echo(f"Not saved: {error}.")
            return
        self.counts.edited += 1

    # --- rejecting and merging entries (no bullet lost without a decision) ---

    def _reject_entry(self, entry: Fact) -> bool:
        """Decide every bullet not said elsewhere, then reject. False when cancelled."""
        reason = reason_prompt()
        plan: list[tuple[str, Fact, str | None]] = []  # (action, bullet, target id)
        for match in review.bullet_matches(entry.id, **self._kw()):
            if match.verdict == "same":
                continue
            if match.verdict == "similar" and match.match is not None:
                typer.echo(f"\n{match.bullet.text}\n  is like {match.match.id}: {match.match.text}")
                if ask("[d]uplicate, [k]eep", "dk") == "d":
                    plan.append(("merge", match.bullet, match.match.id))
                    continue
            typer.echo(f"\nOnly here: {match.bullet.text}")
            choice = ask("[m]ove to another entry, [r]eject, [c]ancel", "mrc")
            if choice == "c":
                typer.echo("Cancelled; nothing changed.")
                return False
            target = self._choose_entry(entry, entry.text) if choice == "m" else None
            if choice == "m" and target is None:
                typer.echo("Cancelled; nothing changed.")
                return False
            plan.append(("move" if target else "reject", match.bullet, target))
        for action, bullet, target in plan:
            if action == "merge" and target:
                review.merge(bullet.id, target, **self._kw())
            elif action == "move" and target:
                review.move(bullet.id, target, **self._kw())
        changed = review.reject(entry.id, with_bullets=True, **self._kw())
        self.counts.rejected += sum(1 for fact in changed if fact.status == "rejected")
        self._offer_rule(reason)
        return True

    def _duplicate(self, entry: Fact) -> bool:
        """Merge `entry` into the entry it repeats. False when cancelled."""
        into = self._choose_entry(entry, entry.text)
        if into is None:
            return False
        facts = self._facts()
        kept_bullets = [f for f in facts.values() if f.part_of == into and f.status != "rejected"]
        moving = {f.id for f in facts.values() if f.part_of == entry.id and f.status != "rejected"}
        typer.echo(f"{entry.id} and its {len(moving)} bullets go into {into}.")
        if not typer.confirm("Merge?", default=False):
            return False
        changed = review.merge(entry.id, into, **self._kw())
        self.counts.rejected += sum(1 for fact in changed if fact.status == "rejected")
        for moved in (f for f in changed if f.id in moving and f.status != "rejected"):
            self._maybe_same(moved, kept_bullets)
        return True

    def _maybe_same(self, moved: Fact, kept: list[Fact]) -> None:
        """After a merge, ask about a moved bullet that looks like one already there."""
        best = max(kept, key=lambda k: similarity(moved.text, k.text), default=None)
        if best is None or similarity(moved.text, best.text) < SIMILAR:
            return
        typer.echo(f"\n{moved.text}\n  is like {best.id}: {best.text}")
        if ask("[d]uplicate, [k]eep", "dk") == "d":
            review.merge(moved.id, best.id, **self._kw())
            self.counts.rejected += 1

    def _choose_entry(self, fact: Fact, like: str) -> str | None:
        """Pick another live entry of the same kind; the closest by text is the default."""
        own = fact.part_of or fact.id
        candidates = sorted(
            (f for f in self._facts().values() if self._is_entry(f) and f.kind == fact.kind),
            key=lambda f: (-similarity(like, f.text), f.id),
        )
        candidates = [c for c in candidates if c.id != own]
        if not candidates:
            typer.echo(f"There is no other {fact.kind} entry.")
            return None
        for number, candidate in enumerate(candidates, start=1):
            typer.echo(f"  {number}. {candidate.id}  {candidate.text}")
        while True:
            number = typer.prompt("Entry number (0 to cancel)", default=1, type=int)
            if number == 0:
                return None
            if 1 <= number <= len(candidates):
                return candidates[number - 1].id

    def _orphan(self, orphan: Fact) -> None:
        typer.echo(f"\nNo entry: {orphan.id} | {orphan.text}   (entry {orphan.part_of} is gone)")
        choice = ask("[m]ove to an entry, [r]eject, [s]kip, [q]uit", "mrsq")
        if choice == "m":
            target = self._choose_entry(orphan, orphan.text)
            if target:
                review.move(orphan.id, target, **self._kw())
        elif choice == "r":
            review.reject(orphan.id, **self._kw())
            self.counts.rejected += 1
        elif choice == "q":
            raise _Quit

    # --- skills ---

    def _skills(self) -> None:
        groups: dict[str, list[Fact]] = {}
        for fact in self._facts().values():
            if fact.kind == "skill" and fact.status == "proposed":
                groups.setdefault(fact.details.get("category", "skills"), []).append(fact)
        facts = self._facts()
        for category, skills in sorted(groups.items()):
            typer.echo(f"\n{category}:")
            for skill in skills:
                links = ", ".join(_link(facts, target) for target in skill.proven_by)
                used = f"  (used in {links})" if links else ""
                typer.echo(f"  {skill.id}  {skill.text}{used}{_origin(skill)}")
            choice = ask("[c]onfirm all, [o]ne by one, [r]eject all, [s]kip, [q]uit", "corsq")
            if choice == "c":
                for skill in skills:
                    self._confirm(skill)
            elif choice == "o":
                self._one_by_one(skills)
            elif choice == "r":
                for skill in skills:
                    review.reject(skill.id, **self._kw())
                self.counts.rejected += len(skills)
            elif choice == "q":
                raise _Quit

    # --- rules ---

    def _offer_rule(self, reason: str) -> None:
        """After a reject with a reason: save the reason as a rule for future ingests?"""
        if not reason:
            return
        choice = ask("Save as a rule for future ingests? [y]es, [n]o, [e]dit", "yne")
        note = reason if choice == "y" else _edited_note(reason) if choice == "e" else None
        if note and save_rule(note, "review", self.store, self.user_id):
            self.counts.rules += 1


def decide_suggestions(
    suggestions: list[MemorySuggestion], origin: memory.Origin, store: BaseStore, user_id: str
) -> int:
    """Ask y / n / e / s for each suggestion; return how many rules were saved."""
    saved = 0
    for suggestion in suggestions:
        typer.echo(f"\nSuggested rule: {suggestion.note}\n  why: {suggestion.reason}")
        choice = ask("[y]es, [n]o, [e]dit, [s]kip", "ynes")
        if choice == "s":
            continue
        note = _edited_note(suggestion.note) if choice == "e" else None
        if choice == "e" and note is None:
            continue
        try:
            memory.decide_suggestion(
                suggestion.id, choice != "n", note, origin, user_id=user_id, store=store
            )
        except memory.RuleError as error:
            typer.echo(f"Not saved: {error}. It stays pending.")
            continue
        saved += choice != "n"
    return saved


def save_rule(note: str, origin: memory.Origin, store: BaseStore, user_id: str) -> bool:
    """Save a rule the user approved; print why when it is refused. True when saved."""
    try:
        memory.add_rule(note, origin, user_id=user_id, store=store)
    except memory.RuleError as error:
        typer.echo(f"Not saved: {error}.")
        return False
    return True


def _edited_note(note: str) -> str | None:
    saved = approvals.edit_text(note + "\n")
    text = " ".join((saved or "").split())
    return text or None


def reason_prompt() -> str:
    """Ask for an optional reason; empty when the user just presses Enter."""
    return typer.prompt("Reason (optional)", default="", show_default=False).strip()


def _origin(fact: Fact) -> str:
    return "" if fact.proposed_by == "vault" else f" | from {fact.proposed_by}"


def _link(facts: dict[str, Fact], target: str) -> str:
    fact = facts.get(target)
    if fact is None:
        return target
    return fact.text[:40] + ("" if fact.status == "confirmed" else " (not confirmed)")
