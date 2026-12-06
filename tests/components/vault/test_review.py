"""Reviewing facts: confirm, edit, reject without losing bullets, move, merge (V-002)."""

from collections.abc import Callable

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.review import (
    EDITED,
    FactEdit,
    ReviewError,
    bullet_matches,
    confirm,
    edit,
    merge,
    move,
    orphans,
    pending_facts,
    reject,
)
from hirelight.components.vault.tools import VaultRun
from hirelight.contracts import Evidence, Fact, SourceDocument
from hirelight.storage import load_facts, put_fact

BULLET = "Conducted lab sessions and mentored 100+ students"


def _fact(fact_id: str, text: str, *, kind: str = "project", **fields: object) -> Fact:
    evidence = [Evidence(source_type="cv", source_ref="cv.tex", quote=f"quote of {fact_id}")]
    return Fact(id=fact_id, kind=kind, text=text, evidence=evidence, **fields)


@pytest.fixture
def add(store: InMemoryStore) -> Callable[..., Fact]:
    """Store a fact built from the arguments and return it."""

    def put(fact_id: str, text: str, **fields: object) -> Fact:
        fact = _fact(fact_id, text, **fields)
        put_fact(store, fact)
        return fact

    return put


def _stored(store: InMemoryStore) -> dict[str, Fact]:
    return {fact.id: fact for fact in load_facts(store)}


@pytest.fixture
def two_entries(add: Callable[..., Fact]) -> None:
    """A kept entry with two bullets and a duplicate header with a same, similar and unique one."""
    add("fact_a", "Space Invaders game in C++", status="confirmed")
    add("fact_a1", "Built a 2D arcade shooter in C++ with SFML", part_of="fact_a")
    add("fact_a2", "Added sound and a score table", part_of="fact_a")
    add("fact_b", "Space Invaders project (C++)")
    add("fact_b1", "Added sound and a score table.", part_of="fact_b")  # same words
    add("fact_b2", "Built a 2D arcade style shooter in C++ using SFML", part_of="fact_b")  # similar
    add("fact_b3", "Wrote enemy waves with rising speed", part_of="fact_b")  # unique


def _live_evidence(store: InMemoryStore, without: str) -> set[tuple[str, str | None]]:
    """Evidence (source, quote) of every fact that is not rejected, except `without`'s own."""
    return {
        (e.source_ref, e.quote)
        for f in load_facts(store)
        if f.status != "rejected" and f.id != without
        for e in f.evidence
        if e.source_type == "cv"
    }


# --- pending and confirm ---


def test_pending_facts_are_proposed_and_entries_come_before_their_bullets(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_s", "Python", kind="skill", details={"category": "Languages"})
    add("fact_e1", "Bullet one", part_of="fact_e")
    add("fact_e", "Entry")
    add("fact_c", "Confirmed", status="confirmed")

    assert [f.id for f in pending_facts(store=store)] == ["fact_e", "fact_e1", "fact_s"]


def test_confirm_confirms(store: InMemoryStore, add: Callable[..., Fact]) -> None:
    add("fact_e", "Entry")

    assert confirm("fact_e", store=store).status == "confirmed"
    assert _stored(store)["fact_e"].status == "confirmed"


@pytest.mark.parametrize(
    ("fact_id", "message"),
    [
        ("fact_nope", "unknown fact id"),
        ("fact_r", "rejections are final"),
        ("fact_e1", "confirm its entry fact_e first"),
    ],
)
def test_confirm_refuses(
    store: InMemoryStore, add: Callable[..., Fact], fact_id: str, message: str
) -> None:
    add("fact_e", "Entry")
    add("fact_e1", "Bullet", part_of="fact_e")
    add("fact_r", "Rejected", status="rejected")

    with pytest.raises(ReviewError, match=message):
        confirm(fact_id, store=store)
    assert all(f.status != "confirmed" for f in load_facts(store))


def test_bullet_confirms_after_its_entry(store: InMemoryStore, add: Callable[..., Fact]) -> None:
    add("fact_e", "Entry")
    add("fact_e1", "Bullet", part_of="fact_e")

    confirm("fact_e", store=store)

    assert confirm("fact_e1", store=store).status == "confirmed"


# --- edit ---


def test_edit_keeps_the_document_wording_once(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    original = add("fact_e", BULLET, details={"org": "PUCIT"}, status="confirmed")

    edit("fact_e", FactEdit(text="Mentored 100+ students"), store=store)
    fact = edit("fact_e", FactEdit(text="Mentored over 100 students", details={}), store=store)

    assert fact.text == "Mentored over 100 students"
    assert fact.original_text == BULLET
    assert fact.details == {}
    assert fact.status == "confirmed"
    assert fact.evidence == [*original.evidence, EDITED]


def test_confirm_with_edits(store: InMemoryStore, add: Callable[..., Fact]) -> None:
    add("fact_e", "Entry")

    fact = confirm("fact_e", FactEdit(text="Better entry"), store=store)

    assert (fact.text, fact.original_text, fact.status) == ("Better entry", "Entry", "confirmed")


def test_edit_refuses_empty_text_and_stores_nothing_unchanged(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    before = add("fact_e", "Entry")

    with pytest.raises(ReviewError, match="text is empty"):
        edit("fact_e", FactEdit(text="  "), store=store)
    assert edit("fact_e", FactEdit(text="Entry"), store=store) == before
    assert _stored(store)["fact_e"] == before


def test_reingest_after_an_edit_adds_evidence_instead_of_a_new_fact(
    store: InMemoryStore, run_for: Callable[..., VaultRun], cv_tex: SourceDocument
) -> None:
    fact_id = run_for(cv_tex).propose_fact("experience", BULLET, quote=BULLET).split(":")[0]
    edit(fact_id, FactEdit(text="Mentored 100+ students in lab sessions"), store=store)

    again = run_for(cv_tex)
    again.propose_fact("experience", BULLET, quote=BULLET)

    assert [f.id for f in load_facts(store)] == [fact_id]
    assert again.result.facts_unchanged == [fact_id]


def test_rejected_fact_stays_rejected_after_a_reingest(
    store: InMemoryStore, run_for: Callable[..., VaultRun], cv_tex: SourceDocument
) -> None:
    fact_id = run_for(cv_tex).propose_fact("experience", BULLET, quote=BULLET).split(":")[0]
    reject(fact_id, store=store)

    run_for(cv_tex).propose_fact("experience", BULLET, quote=BULLET)

    [fact] = load_facts(store)
    assert (fact.id, fact.status) == (fact_id, "rejected")


# --- bullet matches and reject ---


@pytest.mark.usefixtures("two_entries")
def test_bullet_matches_labels_same_similar_and_unique(store: InMemoryStore) -> None:
    matches = {m.bullet.id: m for m in bullet_matches("fact_b", store=store)}

    assert {i: (m.verdict, m.match and m.match.id) for i, m in matches.items()} == {
        "fact_b1": ("same", "fact_a2"),
        "fact_b2": ("similar", "fact_a1"),
        "fact_b3": ("unique", None),
    }


def test_bullet_matches_checks_the_document_wording_and_skips_rejected(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_a", "Kept")
    add("fact_a1", "Edited words", part_of="fact_a", original_text="Wrote enemy waves")
    add("fact_r", "Rejected entry", status="rejected")
    add("fact_r1", "Added sound", part_of="fact_r")
    add("fact_x1", "Added a score", part_of="fact_a", status="rejected")
    add("fact_b", "Duplicate")
    add("fact_b1", "Wrote enemy waves", part_of="fact_b")
    add("fact_b2", "Added sound", part_of="fact_b")

    verdicts = {m.bullet.id: m.verdict for m in bullet_matches("fact_b", store=store)}

    assert verdicts == {"fact_b1": "same", "fact_b2": "unique"}


@pytest.mark.usefixtures("two_entries")
def test_reject_without_a_decision_changes_nothing(store: InMemoryStore) -> None:
    before = _stored(store)

    with pytest.raises(ReviewError, match=r"fact_b2 \(similar\), fact_b3 \(unique\)"):
        reject("fact_b", store=store)
    assert _stored(store) == before


@pytest.mark.usefixtures("two_entries")
def test_reject_moving_bullets_loses_nothing(store: InMemoryStore) -> None:
    evidence_before = _live_evidence(store, without="fact_b")

    reject("fact_b", move_bullets_to="fact_a", store=store)

    facts = _stored(store)
    assert facts["fact_b"].status == "rejected"
    assert facts["fact_b1"].status == "rejected"
    assert facts["fact_b1"].evidence[0] in facts["fact_a2"].evidence
    assert (facts["fact_b2"].part_of, facts["fact_b3"].part_of) == ("fact_a", "fact_a")
    assert _live_evidence(store, without="fact_b") == evidence_before


@pytest.mark.usefixtures("two_entries")
def test_reject_with_bullets_rejects_them_on_purpose(store: InMemoryStore) -> None:
    changed = reject("fact_b", with_bullets=True, store=store)

    facts = _stored(store)
    assert {f.id for f in changed} >= {"fact_b", "fact_b1", "fact_b2", "fact_b3"}
    assert all(facts[i].status == "rejected" for i in ("fact_b", "fact_b2", "fact_b3"))


def test_reject_leaves_rejected_bullets_untouched_and_cascades_to_confirmed(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_e", "Entry", status="confirmed")
    add("fact_e1", "Confirmed bullet", part_of="fact_e", status="confirmed")
    old = add("fact_e2", "Old bullet", part_of="fact_e", status="rejected")

    reject("fact_e", with_bullets=True, store=store)

    facts = _stored(store)
    assert facts["fact_e1"].status == "rejected"
    assert facts["fact_e2"] == old


def test_reject_a_single_bullet_needs_no_decision(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_e", "Entry")
    add("fact_e1", "Bullet", part_of="fact_e")

    reject("fact_e1", store=store)

    assert _stored(store)["fact_e1"].status == "rejected"


# --- move and merge ---


def test_move_keeps_confirmed_only_under_a_confirmed_entry(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_a", "Kept", status="confirmed")
    add("fact_b", "Other")
    add("fact_c", "Proposed entry")
    add("fact_b1", "Bullet", part_of="fact_b", status="confirmed")

    [moved] = move("fact_b1", "fact_a", store=store)
    assert (moved.part_of, moved.status) == ("fact_a", "confirmed")
    assert moved.evidence[-1].location == "moved from fact_b"

    [moved] = move("fact_b1", "fact_c", store=store)
    assert (moved.part_of, moved.status) == ("fact_c", "proposed")


def test_move_onto_a_same_words_bullet_merges(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_a", "Kept")
    add("fact_a1", "Added sound", part_of="fact_a")
    add("fact_b", "Other")
    add("fact_b1", "added sound.", part_of="fact_b")

    move("fact_b1", "fact_a", store=store)

    facts = _stored(store)
    assert facts["fact_b1"].status == "rejected"
    assert len(facts["fact_a1"].evidence) == 2


@pytest.mark.parametrize(
    "target",
    ["fact_skill", "fact_rejected", "fact_b", "fact_a1"],
    ids=["other kind", "rejected entry", "own entry", "a bullet"],
)
def test_move_refuses(store: InMemoryStore, add: Callable[..., Fact], target: str) -> None:
    add("fact_a", "Kept")
    add("fact_a1", "Kept bullet", part_of="fact_a")
    add("fact_b", "Other")
    add("fact_b1", "Bullet", part_of="fact_b")
    add("fact_skill", "Python", kind="skill")
    add("fact_rejected", "Gone", status="rejected")

    with pytest.raises(ReviewError):
        move("fact_b1", target, store=store)
    assert _stored(store)["fact_b1"].part_of == "fact_b"


@pytest.mark.usefixtures("two_entries")
def test_merge_a_duplicate_header(store: InMemoryStore) -> None:
    merge("fact_b", "fact_a", store=store)

    facts = _stored(store)
    assert facts["fact_b"].status == "rejected"
    assert facts["fact_b1"].status == "rejected"
    assert facts["fact_b"].evidence[0] in facts["fact_a"].evidence
    assert facts["fact_a"].status == "confirmed"
    assert (facts["fact_b2"].part_of, facts["fact_b3"].part_of) == ("fact_a", "fact_a")
    assert (facts["fact_b2"].status, facts["fact_b3"].status) == ("proposed", "proposed")


@pytest.mark.usefixtures("two_entries")
@pytest.mark.parametrize(
    ("fact_id", "into"), [("fact_b", "fact_b1"), ("fact_b", "fact_skill"), ("fact_b", "fact_b")]
)
def test_merge_refuses(
    store: InMemoryStore, add: Callable[..., Fact], fact_id: str, into: str
) -> None:
    add("fact_skill", "Python", kind="skill")
    before = _stored(store)

    with pytest.raises(ReviewError):
        merge(fact_id, into, store=store)
    assert _stored(store) == before


def test_orphans_are_bullets_of_rejected_or_missing_entries(
    store: InMemoryStore, add: Callable[..., Fact]
) -> None:
    add("fact_r", "Rejected", status="rejected")
    add("fact_r1", "Lost bullet", part_of="fact_r", status="confirmed")
    add("fact_m1", "Bullet of a missing entry", part_of="fact_gone")
    add("fact_p", "Pending entry")
    add("fact_p1", "Pending bullet", part_of="fact_p")

    assert [f.id for f in orphans(store=store)] == ["fact_m1", "fact_r1"]
    assert [f.id for f in pending_facts(store=store)][:1] == ["fact_m1"]
