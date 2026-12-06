"""V-009: export the vault to a Profile JSON and import one back as proposals (PV-11, D53)."""

import fcntl
from collections.abc import Iterator
from pathlib import Path

import pytest
from langgraph.store.sqlite import SqliteStore

from hirelight.components.vault.api import (
    BackupError,
    ExportError,
    VaultBusy,
    export_profile,
    import_profile,
)
from hirelight.contracts import Contact, Evidence, Fact, Preferences, Profile
from hirelight.storage import (
    ProfileReader,
    get_contact,
    get_preferences,
    load_facts,
    load_questions,
    put_contact,
    put_fact,
    put_preferences,
    save_profile,
)

NOTE = [Evidence(source_type="user", source_ref="tailor", quote="I also know Rust")]


@pytest.fixture
def mixed(profile: Profile) -> Profile:
    """bitbyte's profile with one proposed and one rejected fact added."""
    extra = [
        Fact(id="fact_rust", kind="skill", text="Rust", evidence=NOTE, proposed_by="tailor"),
        Fact(id="fact_go", kind="skill", text="Go", evidence=NOTE, status="rejected"),
    ]
    return profile.model_copy(update={"facts": [*profile.facts, *extra]})


@pytest.fixture
def backup(mixed: Profile, tmp_path: Path) -> Path:
    """`mixed` written as an export file."""
    path = tmp_path / "backup.json"
    path.write_text(mixed.model_dump_json(indent=2))
    return path


@pytest.fixture
def importer(sqlite_store: SqliteStore, tmp_path: Path):
    """`import_profile` bound to the store and a temporary data folder."""

    def call(path: Path):
        return import_profile(path, store=sqlite_store, data_dir=tmp_path)

    return call


@pytest.fixture
def held(tmp_path: Path) -> Iterator[object]:
    """Another holder of the vault lock (a separate descriptor)."""
    path = tmp_path / "vault" / "run.lock"
    path.parent.mkdir(parents=True)
    handle = path.open("a")
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    yield handle
    handle.close()


def test_export_keeps_every_fact_and_status(sqlite_store: SqliteStore, mixed: Profile) -> None:
    save_profile(sqlite_store, mixed)

    exported = export_profile(sqlite_store)

    assert {f.id: f.status for f in exported.facts} == {f.id: f.status for f in mixed.facts}
    assert exported.contact == mixed.contact


def test_confirmed_only_export_is_the_reader_view(
    sqlite_store: SqliteStore, mixed: Profile
) -> None:
    save_profile(sqlite_store, mixed)

    exported = export_profile(sqlite_store, confirmed_only=True)

    assert exported.facts == ProfileReader(sqlite_store).facts()
    assert {f.status for f in exported.facts} == {"confirmed"}


def test_export_without_a_contact_is_refused(sqlite_store: SqliteStore) -> None:
    with pytest.raises(ExportError, match="no contact is stored yet"):
        export_profile(sqlite_store)


def test_import_into_an_empty_vault_proposes_every_kept_fact(
    importer, backup: Path, sqlite_store: SqliteStore, mixed: Profile
) -> None:
    counts = importer(backup)

    facts = load_facts(sqlite_store)
    kept = [f for f in mixed.facts if f.status != "rejected"]
    assert counts.proposed == len(kept) and counts.rejected_skipped == 1
    assert {f.status for f in facts} == {"proposed"}
    assert not {f.id for f in facts} & {f.id for f in mixed.facts}
    assert sorted(f.text for f in facts) == sorted(f.text for f in kept)
    rust = next(f for f in facts if f.text == "Rust")
    assert rust.evidence == NOTE and rust.proposed_by == "tailor"
    assert (counts.contact, counts.preferences) == ("saved", "set")


def test_import_remaps_part_of_and_proven_by(
    importer, backup: Path, sqlite_store: SqliteStore, mixed: Profile
) -> None:
    importer(backup)

    by_text = {f.text: f for f in load_facts(sqlite_store)}
    old = {f.id: f for f in mixed.facts}
    for fact in mixed.facts:
        if fact.status == "rejected":
            continue
        new = by_text[fact.text]
        if fact.part_of:
            assert by_text[old[fact.part_of].text].id == new.part_of
        assert sorted(by_text[old[i].text].id for i in fact.proven_by) == sorted(new.proven_by)


def test_importing_twice_adds_nothing(importer, backup: Path, sqlite_store: SqliteStore) -> None:
    importer(backup)
    before = load_facts(sqlite_store)

    counts = importer(backup)

    assert (counts.proposed, counts.evidence_added, counts.questions) == (0, 0, 0)
    assert load_facts(sqlite_store) == before


def test_a_clash_opens_a_question_and_bullets_go_under_the_stored_entry(
    importer, backup: Path, sqlite_store: SqliteStore, mixed: Profile
) -> None:
    stored = next(f for f in mixed.facts if f.id == "fact_exp01")
    other = stored.model_copy(
        update={"id": "fact_mine", "details": {**stored.details, "dates": "Feb 2026 - Present"}}
    )
    put_fact(sqlite_store, other)

    counts = importer(backup)

    assert counts.questions == 1
    [question] = load_questions(sqlite_store)
    assert question.related_fact_ids == ["fact_mine"] and "backup.json says" in question.question
    entries = [f for f in load_facts(sqlite_store) if f.text == stored.text]
    assert [f.id for f in entries] == ["fact_mine"]
    bullets = [f for f in mixed.facts if f.part_of == "fact_exp01"]
    imported = {f.text: f for f in load_facts(sqlite_store)}
    assert {imported[b.text].part_of for b in bullets} == {"fact_mine"}


def test_a_stored_contact_and_preferences_are_kept(
    importer, backup: Path, sqlite_store: SqliteStore
) -> None:
    mine = Contact(name="Hafiz", email="other@example.com")
    put_contact(sqlite_store, mine)
    put_preferences(sqlite_store, Preferences(target_roles=["ML Engineer"]))

    counts = importer(backup)

    assert counts.contact.startswith("differs: ") and "email" in counts.contact
    assert counts.preferences == "kept"
    assert get_contact(sqlite_store) == mine
    assert get_preferences(sqlite_store).target_roles == ["ML Engineer"]


def test_default_preferences_are_replaced(
    importer, backup: Path, sqlite_store: SqliteStore, mixed: Profile
) -> None:
    put_contact(sqlite_store, mixed.contact)  # also stores default preferences

    counts = importer(backup)

    assert (counts.contact, counts.preferences) == ("kept", "set")
    assert get_preferences(sqlite_store) == mixed.preferences


@pytest.mark.parametrize(
    ("content", "reason"),
    [("not json", "not a profile"), ('{"contact": {"name": "x"}, "facts": [1]}', "not a profile")],
)
def test_a_bad_file_stores_nothing(
    importer, tmp_path: Path, sqlite_store: SqliteStore, content: str, reason: str
) -> None:
    path = tmp_path / "bad.json"
    path.write_text(content)

    with pytest.raises(BackupError, match=reason):
        importer(path)

    assert load_facts(sqlite_store) == [] and get_contact(sqlite_store) is None


def test_a_missing_file_is_one_line(importer, tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="cannot read"):
        importer(tmp_path / "nope.json")


def test_round_trip_keeps_texts_and_links(
    importer, sqlite_store: SqliteStore, profile: Profile, tmp_path: Path
) -> None:
    path = tmp_path / "backup.json"
    path.write_text(profile.model_dump_json())
    importer(path)
    for fact in load_facts(sqlite_store):
        put_fact(sqlite_store, fact.model_copy(update={"status": "confirmed"}))

    again = export_profile(sqlite_store)

    def shape(p: Profile) -> set[tuple]:
        text = {f.id: f.text for f in p.facts}
        return {
            (f.kind, f.text, text.get(f.part_of), tuple(sorted(text[i] for i in f.proven_by)))
            for f in p.facts
        }

    assert shape(again) == shape(profile)


def test_import_while_a_run_holds_the_lock(importer, backup: Path, held: object) -> None:
    with pytest.raises(VaultBusy):
        importer(backup)
