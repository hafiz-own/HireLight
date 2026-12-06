"""V-007: other components file proposals; the vault keeps them honest (PV-8, D51)."""

import fcntl
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from langgraph.store.sqlite import SqliteStore

from hirelight.components.vault import filing
from hirelight.components.vault.api import ProposalError, VaultBusy, file_proposal
from hirelight.contracts import Evidence, Fact, VaultQuestion
from hirelight.storage import load_facts, load_questions, put_fact

CV = [Evidence(source_type="cv", source_ref="cv.tex", quote="Space Invaders")]
LINK = "https://github.com/hafiz-own/space_invaders"


@pytest.fixture
def stored(sqlite_store: SqliteStore) -> SqliteStore:
    """A confirmed Space Invaders entry with a link, and a confirmed Python skill."""
    put_fact(
        sqlite_store,
        Fact(
            id="fact_si",
            kind="project",
            text="Space Invaders project built with C++",
            details={"name": "Space Invaders", "link": LINK},
            evidence=CV,
            status="confirmed",
        ),
    )
    put_fact(
        sqlite_store,
        Fact(id="fact_py", kind="skill", text="Python", evidence=CV, status="confirmed"),
    )
    return sqlite_store


@pytest.fixture
def file(stored: SqliteStore, tmp_path: Path):
    """`file_proposal` bound to the store and a temporary data folder."""

    def call(*args: object, **kwargs: object) -> Fact | VaultQuestion:
        return file_proposal(*args, store=stored, data_dir=tmp_path, **kwargs)

    return call


@pytest.fixture
def held(tmp_path: Path) -> Iterator[object]:
    """Another holder of the vault lock (a separate descriptor); yields its file handle."""
    path = tmp_path / "vault" / "run.lock"
    path.parent.mkdir(parents=True)
    handle = path.open("a")
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    yield handle
    handle.close()


def test_a_filed_fact_is_proposed_with_the_users_words(file, stored: SqliteStore) -> None:
    fact = file("tailor", "skill", "Docker", "I also know Docker, used it at work")

    assert isinstance(fact, Fact)
    assert fact.status == "proposed"
    assert fact.proposed_by == "tailor"
    assert fact.evidence == [
        Evidence(
            source_type="user", source_ref="tailor", quote="I also know Docker, used it at work"
        )
    ]
    assert fact in load_facts(stored)


def test_a_filed_bullet_hangs_under_its_entry(file) -> None:
    fact = file(
        "prep",
        "project",
        "Added a high-score table",
        "I added a high-score table",
        part_of="fact_si",
    )

    assert fact.part_of == "fact_si" and fact.status == "proposed"


@pytest.mark.parametrize(
    ("args", "kwargs", "reason"),
    [
        (("tailor", "skill", "Docker", "  "), {}, "user_words"),
        (("tailor", "skill", " ", "I know Docker"), {}, "text"),
        (("vault", "skill", "Docker", "I know Docker"), {}, "component"),
        ((" ", "skill", "Docker", "I know Docker"), {}, "component"),
        (("tailor", "hobby", "Chess", "I play chess"), {}, "kind"),
        (("tailor", "project", "A bullet", "my words"), {"part_of": "fact_missing"}, "part_of"),
    ],
)
def test_bad_proposals_are_refused(
    file, stored: SqliteStore, args: tuple, kwargs: dict, reason: str
) -> None:
    before = load_facts(stored)

    with pytest.raises(ProposalError, match=reason):
        file(*args, **kwargs)

    assert load_facts(stored) == before


def test_a_rejected_parent_is_refused(file, stored: SqliteStore) -> None:
    put_fact(
        stored, Fact(id="fact_gone", kind="project", text="Old", evidence=CV, status="rejected")
    )

    with pytest.raises(ProposalError, match="part_of"):
        file("tailor", "project", "A bullet", "my words", part_of="fact_gone")


def test_the_same_text_adds_evidence_to_a_confirmed_fact(file, stored: SqliteStore) -> None:
    before = {f.id: f for f in load_facts(stored)}["fact_py"]

    result = file("tailor", "skill", "python", "Python is my main language")

    assert isinstance(result, Fact) and result.id == "fact_py"
    assert (result.status, result.text, result.details) == ("confirmed", "Python", {})
    assert result.evidence == [*before.evidence, result.evidence[-1]]
    assert result.evidence[-1].source_ref == "tailor"
    assert len(load_facts(stored)) == 2


def test_a_clashing_entry_opens_a_question_once(file, stored: SqliteStore) -> None:
    other = "https://github.com/hafiz-own/invaders"
    args = ("writer", "project", "Space Invaders project built with C++", f"it lives at {other}")

    first = file(*args, details={"name": "Space Invaders", "link": other})
    again = file(*args, details={"name": "Space Invaders", "link": other})

    assert isinstance(first, VaultQuestion)
    assert first.kind == "conflict" and first.field == "link"
    assert first.options[0].details["link"] == LINK  # option 0 keeps the stored fact
    assert first.options[1].details["link"] == other
    assert first.options[1].evidence.source_ref == "writer"
    assert again.id == first.id
    assert [q.id for q in load_questions(stored)] == [first.id]
    assert len(load_facts(stored)) == 2  # no fact stored


def test_filing_never_confirms_or_changes_a_confirmed_fact(file, stored: SqliteStore) -> None:
    file("tailor", "skill", "Docker", "I know Docker")
    file("tailor", "skill", "Python", "I know Python")
    file("tailor", "project", "Added sound", "I added sound", part_of="fact_si")
    file("writer", "project", "Space Invaders project built with C++", "x", details={"link": "y"})

    facts = {f.id: f for f in load_facts(stored)}
    confirmed = {i for i, f in facts.items() if f.status == "confirmed"}
    assert confirmed == {"fact_si", "fact_py"}
    assert facts["fact_si"].details == {"name": "Space Invaders", "link": LINK}
    assert facts["fact_py"].text == "Python"


def test_filing_waits_then_gives_up_while_a_run_holds_the_lock(
    file, held: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(filing, "FILE_WAIT_SECONDS", 0.3)

    with pytest.raises(VaultBusy):
        file("tailor", "skill", "Docker", "I know Docker")


def test_filing_goes_ahead_when_the_run_ends(file, held, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(filing, "FILE_WAIT_SECONDS", 5)
    threading.Timer(0.2, held.close).start()  # the run ends; closing frees the lock

    assert file("tailor", "skill", "Docker", "I know Docker").status == "proposed"
