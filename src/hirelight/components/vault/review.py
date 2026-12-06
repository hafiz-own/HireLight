"""Reviewing facts: the user confirms, edits, rejects, moves and merges (V-002, D46).

Plain Python, no model: every decision is the user's. Two rules hold throughout:

- a bullet is confirmed only after its entry, so no confirmed fact hangs under an
  unconfirmed one;
- rejecting an entry never loses a bullet without a decision: a bullet said elsewhere in
  the same words gives its evidence to that copy, anything else waits for the user.
"""

from typing import Literal

from langgraph.store.base import BaseStore
from pydantic import BaseModel

from hirelight.components.vault.store import resolve_store
from hirelight.components.vault.text import SIMILAR, same_text, similarity
from hirelight.components.vault.tools import ENTRY_KINDS
from hirelight.contracts import Evidence, Fact, utc_now
from hirelight.storage import load_facts, put_fact

Facts = dict[str, Fact]


class ReviewError(ValueError):
    """A review decision that cannot be applied as asked. Nothing was changed."""


class FactEdit(BaseModel):
    """What the user changed in a fact; `None` leaves a field as it is."""

    text: str | None = None
    details: dict[str, str] | None = None


class BulletMatch(BaseModel):
    """Whether a bullet of an entry is also said somewhere else in the profile."""

    bullet: Fact
    verdict: Literal["same", "similar", "unique"]
    match: Fact | None = None  # the copy elsewhere (best score); None when unique
    score: float = 0.0


EDITED = Evidence(source_type="user", source_ref="vault review")


# --- Reading ---


def pending_facts(*, user_id: str = "default", store: BaseStore | None = None) -> list[Fact]:
    """Proposed facts in review order: entries each followed by their bullets, then the rest.

    Bullets whose entry is rejected or missing are orphans (see `orphans`) and come first.
    """
    facts = _facts(resolve_store(store), user_id)
    ordered = [fact for fact in _orphans(facts) if fact.status == "proposed"]
    for entry in facts.values():
        if entry.part_of is None and entry.kind in ENTRY_KINDS and entry.status != "rejected":
            if entry.status == "proposed":
                ordered.append(entry)
            ordered += [b for b in _bullets(facts, entry.id) if b.status == "proposed"]
    skills = sorted(
        (f for f in facts.values() if f.kind == "skill" and f.status == "proposed"),
        key=lambda f: (f.details.get("category", ""), f.id),
    )
    placed = {fact.id for fact in [*ordered, *skills]}
    others = [f for f in facts.values() if f.status == "proposed" and f.id not in placed]
    return ordered + skills + others


def orphans(*, user_id: str = "default", store: BaseStore | None = None) -> list[Fact]:
    """Bullets that are not rejected but whose entry is rejected or missing."""
    return _orphans(_facts(resolve_store(store), user_id))


def bullet_matches(
    entry_id: str, *, user_id: str = "default", store: BaseStore | None = None
) -> list[BulletMatch]:
    """For each bullet of `entry_id` that is not rejected: is it said elsewhere, and where?"""
    facts = _facts(resolve_store(store), user_id)
    return _matches(facts, _get(facts, entry_id))


# --- Decisions ---


def confirm(
    fact_id: str,
    edits: FactEdit | None = None,
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> Fact:
    """Confirm a fact, after applying `edits`. A bullet needs its entry confirmed first."""
    store = resolve_store(store)
    facts = _facts(store, user_id)
    fact = _get_open(facts, fact_id)
    if fact.part_of is not None:
        parent = facts.get(fact.part_of)
        if parent is None or parent.status != "confirmed":
            raise ReviewError(f"confirm its entry {fact.part_of} first")
    if edits is not None:
        fact = _edit(store, user_id, facts, fact, edits)
    if fact.status == "confirmed":
        return fact
    return _save(store, user_id, facts, fact, status="confirmed")


def edit(
    fact_id: str, edits: FactEdit, *, user_id: str = "default", store: BaseStore | None = None
) -> Fact:
    """Change a proposed or confirmed fact's text or details; its status stays."""
    store = resolve_store(store)
    facts = _facts(store, user_id)
    return _edit(store, user_id, facts, _get_open(facts, fact_id), edits)


def reject(
    fact_id: str,
    *,
    move_bullets_to: str | None = None,
    with_bullets: bool = False,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> list[Fact]:
    """Reject a fact; for an entry, decide its bullets first. Returns every fact changed.

    Bullets said in the same words under another entry give that copy their evidence and
    are rejected. Any other bullet needs `move_bullets_to` (moved there) or `with_bullets`
    (rejected on purpose); without either, `ReviewError` names them and nothing changes.
    """
    if move_bullets_to and with_bullets:
        raise ReviewError("give either move_bullets_to or with_bullets, not both")
    store = resolve_store(store)
    facts = _facts(store, user_id)
    fact = _get_open(facts, fact_id)
    matches = _matches(facts, fact)
    undecided = [m for m in matches if m.verdict != "same"]
    if undecided and not (move_bullets_to or with_bullets):
        names = ", ".join(f"{m.bullet.id} ({m.verdict})" for m in undecided)
        raise ReviewError(f"these bullets are not said elsewhere; move or reject them: {names}")
    target = _check_new_parent(facts, move_bullets_to, fact) if move_bullets_to else None
    changed: list[Fact] = []
    for m in matches:
        if m.verdict == "same" and m.match is not None:
            changed += _absorb(store, user_id, facts, m.bullet, m.match)
        elif target is not None:
            changed += _move(store, user_id, facts, m.bullet, target)
        else:
            changed.append(_save(store, user_id, facts, m.bullet, status="rejected"))
    changed.append(_save(store, user_id, facts, facts[fact.id], status="rejected"))
    return changed


def move(
    fact_id: str,
    new_parent_id: str,
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
) -> list[Fact]:
    """Hang a bullet under another entry of the same kind. Returns every fact changed.

    It stays confirmed only if it was and the new entry is confirmed; otherwise it goes
    back to review. A bullet with the same words under the new entry absorbs it instead.
    """
    store = resolve_store(store)
    facts = _facts(store, user_id)
    bullet = _get_open(facts, fact_id)
    if bullet.part_of is None:
        raise ReviewError(f"{fact_id} is not a bullet; only bullets move")
    parent = _check_new_parent(facts, new_parent_id, bullet)
    return _move(store, user_id, facts, bullet, parent)


def merge(
    fact_id: str, into_id: str, *, user_id: str = "default", store: BaseStore | None = None
) -> list[Fact]:
    """Merge a duplicate into the fact it repeats; returns every fact changed.

    The duplicate's evidence goes to `into_id` and it is rejected. For an entry, each of
    its bullets is moved under `into_id`, or absorbed by a bullet there with the same words.
    """
    store = resolve_store(store)
    facts = _facts(store, user_id)
    duplicate, into = _get_open(facts, fact_id), _get_open(facts, into_id)
    if duplicate.id == into.id or duplicate.kind != into.kind:
        raise ReviewError("merge needs two different facts of the same kind")
    if (duplicate.part_of is None) != (into.part_of is None) or into.part_of == duplicate.id:
        raise ReviewError("merge an entry into an entry, or a bullet into a bullet")
    changed: list[Fact] = []
    for bullet in _bullets(facts, duplicate.id):
        changed += _move(store, user_id, facts, bullet, facts[into.id])
    return changed + _absorb(store, user_id, facts, facts[duplicate.id], facts[into.id])


# --- Helpers ---


def _facts(store: BaseStore, user_id: str) -> Facts:
    return {fact.id: fact for fact in load_facts(store, user_id)}


def _get(facts: Facts, fact_id: str) -> Fact:
    fact = facts.get(fact_id)
    if fact is None:
        raise ReviewError(f"unknown fact id {fact_id}")
    return fact


def _get_open(facts: Facts, fact_id: str) -> Fact:
    """A fact that is not rejected (rejections are final in V-002)."""
    fact = _get(facts, fact_id)
    if fact.status == "rejected":
        raise ReviewError(f"{fact_id} is rejected; rejections are final")
    return fact


def _save(store: BaseStore, user_id: str, facts: Facts, fact: Fact, **update: object) -> Fact:
    """Store `fact` with `update` applied and keep `facts` current."""
    saved = fact.model_copy(update={**update, "updated_at": utc_now()})
    put_fact(store, saved, user_id)
    facts[saved.id] = saved
    return saved


def _bullets(facts: Facts, entry_id: str) -> list[Fact]:
    """Bullets of an entry that are not rejected, in id order."""
    return [f for f in facts.values() if f.part_of == entry_id and f.status != "rejected"]


def _orphans(facts: Facts) -> list[Fact]:
    return [
        fact
        for fact in facts.values()
        if fact.part_of is not None
        and fact.status != "rejected"
        and (fact.part_of not in facts or facts[fact.part_of].status == "rejected")
    ]


def _texts(fact: Fact) -> list[str]:
    """The fact's text and, after a user edit, the document's wording."""
    return [text for text in (fact.text, fact.original_text) if text]


def _said_same(a: Fact, b: Fact) -> bool:
    return any(same_text(x, y) for x in _texts(a) for y in _texts(b))


def _matches(facts: Facts, entry: Fact) -> list[BulletMatch]:
    """Each bullet of `entry` against bullets of the same kind under other live entries."""
    live = {f.id for f in facts.values() if f.part_of is None and f.status != "rejected"} - {
        entry.id
    }
    candidates = [
        f
        for f in facts.values()
        if f.part_of in live and f.kind == entry.kind and f.status != "rejected"
    ]
    matches = []
    for bullet in _bullets(facts, entry.id):
        same = next((c for c in candidates if _said_same(bullet, c)), None)
        if same is not None:
            matches.append(BulletMatch(bullet=bullet, verdict="same", match=same, score=100.0))
            continue
        # max() keeps the first of equal scores, and candidates are in id order.
        best = max(candidates, key=lambda c: similarity(bullet.text, c.text), default=None)
        score = similarity(bullet.text, best.text) if best else 0.0
        if best is not None and score >= SIMILAR:
            matches.append(BulletMatch(bullet=bullet, verdict="similar", match=best, score=score))
        else:
            matches.append(BulletMatch(bullet=bullet, verdict="unique", score=score))
    return matches


def _edit(store: BaseStore, user_id: str, facts: Facts, fact: Fact, edits: FactEdit) -> Fact:
    """Apply `edits`; the first text edit keeps the document's wording in `original_text`."""
    update: dict[str, object] = {}
    if edits.text is not None:
        text = edits.text.strip()
        if not text:
            raise ReviewError("text is empty")
        if text != fact.text:
            update["text"] = text
            if fact.original_text is None:
                update["original_text"] = fact.text
    if edits.details is not None and edits.details != fact.details:
        update["details"] = dict(edits.details)
    if not update:
        return fact
    if EDITED not in fact.evidence:
        update["evidence"] = [*fact.evidence, EDITED]
    return _save(store, user_id, facts, fact, **update)


def _absorb(store: BaseStore, user_id: str, facts: Facts, source: Fact, target: Fact) -> list[Fact]:
    """`target` gains `source`'s evidence, then `source` is rejected: no evidence is lost."""
    target = facts[target.id]
    new = [e for e in source.evidence if e not in target.evidence]
    if new:
        target = _save(store, user_id, facts, target, evidence=[*target.evidence, *new])
    return [_save(store, user_id, facts, source, status="rejected"), target]


def _check_new_parent(facts: Facts, parent_id: str, fact: Fact) -> Fact:
    """The entry `fact` (or `fact`'s bullets) may move under, or `ReviewError`."""
    parent = _get(facts, parent_id)
    own_entry = fact.part_of if fact.part_of is not None else fact.id
    if (
        parent.part_of is not None
        or parent.kind != fact.kind
        or parent.status == "rejected"
        or parent.id == own_entry
    ):
        raise ReviewError(f"{parent_id} is not another live {fact.kind} entry")
    return parent


def _move(store: BaseStore, user_id: str, facts: Facts, bullet: Fact, parent: Fact) -> list[Fact]:
    """Hang `bullet` under `parent`, or let a same-words bullet there absorb it."""
    twin = next((b for b in _bullets(facts, parent.id) if _said_same(bullet, b)), None)
    if twin is not None:
        return _absorb(store, user_id, facts, bullet, twin)
    keeps = bullet.status == "confirmed" and parent.status == "confirmed"
    moved_from = Evidence(
        source_type="user", source_ref="vault review", location=f"moved from {bullet.part_of}"
    )
    return [
        _save(
            store,
            user_id,
            facts,
            bullet,
            part_of=parent.id,
            status="confirmed" if keeps else "proposed",
            evidence=[*bullet.evidence, moved_from],
        )
    ]
