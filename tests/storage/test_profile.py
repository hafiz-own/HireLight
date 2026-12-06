"""Saving the profile and reading it back through `ProfileReader`."""

import json
from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings
from langgraph.store.memory import InMemoryStore
from langgraph.store.sqlite import SqliteStore

from hirelight.contracts import Contact, Evidence, Fact, Preferences, Profile, VaultQuestion
from hirelight.storage import (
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
    assert hidden.isdisjoint(hit.fact.id for hit in reader.search(TEMPTING_TEXT, limit=60))
    assert len(reader.facts()) == 57


def test_rejected_fact_leaves_search(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)
    fact = unconfirmed_fact("fact_flip", "confirmed")
    put_fact(sqlite_store, fact)
    reader = ProfileReader(sqlite_store)
    assert reader.search(TEMPTING_TEXT, limit=1)[0].fact.id == "fact_flip"

    put_fact(sqlite_store, fact.model_copy(update={"status": "rejected"}))

    assert "fact_flip" not in {h.fact.id for h in reader.search(TEMPTING_TEXT, limit=60)}


def test_facts_filtered_by_kind(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)

    projects = ProfileReader(sqlite_store).facts(kind="project")

    assert projects
    assert {fact.kind for fact in projects} == {"project"}


def test_search_ranks_relevant_facts_first(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)

    results = ProfileReader(sqlite_store).search("Python LangChain FastAPI", limit=3)

    # Text to Scene Generator: exactly that stack. Its bullets carry the entry's tech, so
    # the top hit may be the entry or one of its bullets.
    assert "fact_proj01" in (results[0].fact.id, results[0].fact.part_of)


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
    file_hits, store_hits = from_file.search(query, limit=3), from_store.search(query, limit=3)
    assert [h.fact for h in file_hits] == [h.fact for h in store_hits]
    # SQLite keeps vectors as float32, so scores agree only approximately.
    assert [h.score for h in file_hits] == pytest.approx([h.score for h in store_hits])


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


def _linked_facts(parent_status: str) -> list[Fact]:
    """A project (with `parent_status`), a confirmed bullet under it and a confirmed skill."""
    evidence = [Evidence(source_type="cv", source_ref="cv.tex")]
    project = Fact(
        id="fact_p", kind="project", text="Game", status=parent_status, evidence=evidence
    )
    bullet = Fact(
        id="fact_b",
        kind="project",
        text="Built a Python game",
        part_of="fact_p",
        status="confirmed",
        evidence=evidence,
    )
    skill = Fact(
        id="fact_s",
        kind="skill",
        text="Python",
        proven_by=["fact_p", "fact_b"],
        status="confirmed",
        evidence=evidence,
    )
    return [project, bullet, skill]


@pytest.mark.parametrize("parent_status", ["proposed", "rejected"])
def test_reader_never_returns_a_bullet_of_an_unconfirmed_entry(
    sqlite_store: SqliteStore, profile: Profile, parent_status: str
) -> None:
    save_profile(sqlite_store, profile.model_copy(update={"facts": _linked_facts(parent_status)}))
    reader = ProfileReader(sqlite_store)

    assert "fact_b" not in [f.id for f in reader.facts()]
    assert reader.fact("fact_b") is None
    assert "fact_b" not in [h.fact.id for h in reader.search("python game", limit=10)]


@pytest.mark.parametrize("parent_status", ["proposed", "rejected"])
def test_reader_drops_links_to_unconfirmed_facts(
    sqlite_store: SqliteStore, profile: Profile, parent_status: str
) -> None:
    save_profile(sqlite_store, profile.model_copy(update={"facts": _linked_facts(parent_status)}))
    reader = ProfileReader(sqlite_store)

    skill = reader.fact("fact_s")
    assert skill is not None
    # The bullet is hidden with its parent, so neither link may be handed out.
    assert skill.proven_by == []
    hits = reader.search("python", limit=10)
    assert [h.fact.proven_by for h in hits if h.fact.id == "fact_s"] == [[]]
    assert load_profile(sqlite_store).facts[2].proven_by == ["fact_p", "fact_b"]


def test_reader_keeps_links_between_confirmed_facts(
    sqlite_store: SqliteStore, profile: Profile
) -> None:
    save_profile(sqlite_store, profile.model_copy(update={"facts": _linked_facts("confirmed")}))

    assert ProfileReader(sqlite_store).fact("fact_s").proven_by == ["fact_p", "fact_b"]


def test_reader_from_a_v1_profile_file(tmp_path: Path, profile_path: Path) -> None:
    data = json.loads(profile_path.read_text())
    for fact in data["facts"]:
        fact["schema_version"] = 1
        del fact["original_text"]
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))

    assert len(ProfileReader.from_file(path).facts()) == 57
