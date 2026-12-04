"""Saving the profile and reading it back through `ProfileReader`."""

from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings
from langgraph.store.memory import InMemoryStore
from langgraph.store.sqlite import SqliteStore

from rizzume.contracts import Contact, Evidence, Fact, Preferences, Profile, VaultQuestion
from rizzume.storage import (
    ProfileNotFoundError,
    ProfileReader,
    SearchUnavailableError,
    get_contact,
    load_profile,
    load_questions,
    put_contact,
    put_fact,
    put_preferences,
    put_question,
    save_profile,
)

# Text written to rank first for "Python FastAPI backend" if it ever leaked.
TEMPTING_TEXT = "Python FastAPI backend expert"


def unconfirmed_fact(fact_id: str, status: str) -> Fact:
    return Fact(
        id=fact_id,
        kind="skill",
        text=TEMPTING_TEXT,
        status=status,
        evidence=[Evidence(source_type="user", source_ref="test")],
    )


def test_profile_round_trip(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)

    loaded = load_profile(sqlite_store)

    # The store returns facts sorted by id; their order in the file carries no meaning.
    assert loaded == profile.model_copy(update={"facts": sorted(profile.facts, key=lambda f: f.id)})
    assert len(loaded.facts) == 57


def test_questions_round_trip_and_status_filter(sqlite_store: SqliteStore) -> None:
    open_question = VaultQuestion(question="Which months?", context="CV line 151")
    answered = VaultQuestion(
        question="Team project?",
        context="repo",
        status="answered",
        answer="Solo",
        answered_at="2026-12-04T00:00:00Z",
    )
    for question in (open_question, answered):
        put_question(sqlite_store, question)

    assert {q.id for q in load_questions(sqlite_store)} == {open_question.id, answered.id}
    assert load_questions(sqlite_store, status="open") == [open_question]


def test_reader_returns_only_confirmed_facts(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)
    put_fact(sqlite_store, unconfirmed_fact("fact_proposed", "proposed"))
    put_fact(sqlite_store, unconfirmed_fact("fact_rejected", "rejected"))
    reader = ProfileReader(sqlite_store)

    hidden = {"fact_proposed", "fact_rejected"}
    assert hidden.isdisjoint(fact.id for fact in reader.facts())
    assert reader.fact("fact_proposed") is None
    assert reader.fact("fact_rejected") is None
    assert hidden.isdisjoint(fact.id for fact in reader.search(TEMPTING_TEXT, limit=60))
    assert len(reader.facts()) == 57


def test_rejected_fact_leaves_search(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)
    fact = unconfirmed_fact("fact_flip", "confirmed")
    put_fact(sqlite_store, fact)
    reader = ProfileReader(sqlite_store)
    assert reader.search(TEMPTING_TEXT, limit=1)[0].id == "fact_flip"

    put_fact(sqlite_store, fact.model_copy(update={"status": "rejected"}))

    assert "fact_flip" not in {f.id for f in reader.search(TEMPTING_TEXT, limit=60)}


def test_facts_filtered_by_kind(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)

    projects = ProfileReader(sqlite_store).facts(kind="project")

    assert projects
    assert {fact.kind for fact in projects} == {"project"}


def test_search_ranks_relevant_facts_first(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)

    results = ProfileReader(sqlite_store).search("Python LangChain FastAPI", limit=3)

    assert results[0].id == "fact_proj01"  # Text to Scene Generator: exactly that stack


def test_search_without_embeddings_raises(profile: Profile) -> None:
    store = InMemoryStore()
    save_profile(store, profile)

    with pytest.raises(SearchUnavailableError):
        ProfileReader(store).search("Python")


def test_users_are_isolated(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile.model_copy(update={"user_id": "a"}))

    with pytest.raises(ProfileNotFoundError):
        ProfileReader(sqlite_store, user_id="b").contact()
    assert ProfileReader(sqlite_store, user_id="b").facts() == []


def test_load_profile_unknown_user_raises(sqlite_store: SqliteStore) -> None:
    with pytest.raises(ProfileNotFoundError, match="nobody"):
        load_profile(sqlite_store, user_id="nobody")


def test_file_and_store_readers_agree(
    sqlite_store: SqliteStore, profile: Profile, profile_path: Path, embeddings: Embeddings
) -> None:
    """FD-2: a JSON file and the live store give the same answers through one reader."""
    save_profile(sqlite_store, profile)
    from_store = ProfileReader(sqlite_store)
    from_file = ProfileReader.from_file(profile_path, embeddings, dims=embeddings.DIMS)

    assert from_file.contact() == from_store.contact()
    assert from_file.preferences() == from_store.preferences()
    assert from_file.facts() == from_store.facts()
    query = "Python LangChain FastAPI"
    assert from_file.search(query, limit=1) == from_store.search(query, limit=1)


def test_from_file_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        ProfileReader.from_file(tmp_path / "missing.json")


def test_contact_round_trip_makes_a_loadable_profile() -> None:
    store = InMemoryStore()
    assert get_contact(store) is None

    put_contact(store, Contact(name="Hafiz Own", email="a@b.pk"))

    assert get_contact(store) == Contact(name="Hafiz Own", email="a@b.pk")
    profile = load_profile(store)
    assert profile.contact.name == "Hafiz Own"
    assert profile.preferences == Preferences()


def test_put_contact_keeps_existing_preferences() -> None:
    store = InMemoryStore()
    put_preferences(store, Preferences(cities=["Lahore"]))

    put_contact(store, Contact(name="Hafiz Own"))

    assert ProfileReader(store).preferences().cities == ["Lahore"]
