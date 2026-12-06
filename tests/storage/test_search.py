"""V-007: search text, embed status, ranked search, rerank and `facts_for_skill` (D51).

Offline: the keyword embedding from `tests/conftest.py` and a scripted fake chat model.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings
from langgraph.store.memory import InMemoryStore
from langgraph.store.sqlite import SqliteStore

from hirelight.contracts import Evidence, Fact, FactHit, Profile
from hirelight.storage import (
    ProfileReader,
    ReindexCounts,
    SearchUnavailableError,
    connect,
    count_unsearchable,
    load_facts,
    open_store,
    put_fact,
    reindex_facts,
    save_profile,
)
from hirelight.storage.profile import (
    FACTS,
    MAX_WORD_BOOST,
    WORD_BOOST,
    _boost,
    query_words,
    search_text,
    skills_match,
    text_words,
    word_matches,
)
from hirelight.testing import FakeChatModel, tool_call

EVIDENCE = [Evidence(source_type="user", source_ref="test", quote="said so")]

# D51 answer 4: each query's target entry (or one of its bullets) must come first.
ACCEPTANCE = {
    "Python backend API job": "fact_proj01",  # Text to Scene Generator
    "C++ game developer": "fact_proj02",  # Space Invaders
    "SQL database design role": "fact_proj04",  # Inventory Management System
}


class FailingEmbeddings(Embeddings):
    """An embeddings model whose server is down."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise ConnectionError("ollama not running")

    def embed_query(self, text: str) -> list[float]:
        raise ConnectionError("ollama not running")


class PrefixRecorder(Embeddings):
    """Wraps an embeddings model, records every text, and has a `query_prefix`."""

    query_prefix = "Q: "

    def __init__(self, inner: Embeddings) -> None:
        self.inner = inner
        self.texts: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.texts += texts
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        self.texts.append(text)
        return self.inner.embed_query(text)


@pytest.fixture
def reader(sqlite_store: SqliteStore, profile: Profile) -> ProfileReader:
    """A reader over bitbyte's profile in a SQLite store with the keyword embedding."""
    save_profile(sqlite_store, profile)
    return ProfileReader(sqlite_store)


@pytest.fixture
def raw(sqlite_store: SqliteStore) -> Callable[[str], dict]:
    """The stored item value of a fact, store-only keys included."""
    return lambda fact_id: sqlite_store.get(("default", FACTS), fact_id).value


def family(fact: Fact) -> str:
    """The entry a fact belongs to: itself for an entry, its parent for a bullet."""
    return fact.part_of or fact.id


def fact(fact_id: str, text: str, status: str = "confirmed", **fields: object) -> Fact:
    return Fact(id=fact_id, kind="project", text=text, evidence=EVIDENCE, status=status, **fields)


# --- Search text and embed status ---


def test_bullet_search_text_holds_parent_and_tech(reader: ProfileReader, raw: Callable) -> None:
    value = raw("fact_proj01b3")

    assert value["search_text"].startswith("Built backend APIs")
    assert " | Text to Scene Generator project" in value["search_text"]
    assert value["search_text"].endswith(
        "tech: Python, LangChain, FastAPI, MySql, Gemini, JS | repo: story scene"
    )
    assert value["embedded"] is True


def test_entry_search_text_has_its_own_tech(reader: ProfileReader, raw: Callable) -> None:
    assert raw("fact_proj02")["search_text"] == (
        "Space Invaders project built with C++, Raylib, OOP | tech: C++, Raylib, OOP"
        " | repo: space invaders"
    )


def test_search_text_leaves_out_empty_parts() -> None:
    assert search_text(fact("f", "Python"), None) == "Python"


def test_proposed_fact_has_no_search_keys_and_no_vector(
    sqlite_store: SqliteStore, raw: Callable
) -> None:
    put_fact(sqlite_store, fact("fact_new", "Python backend", status="proposed"))

    assert "search_text" not in raw("fact_new")
    assert "embedded" not in raw("fact_new")
    hits = sqlite_store.search(("default", FACTS), query="python backend", limit=10)
    assert "fact_new" not in [item.key for item in hits]


def test_reads_never_carry_store_only_keys(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)

    assert load_facts(sqlite_store) == sorted(profile.facts, key=lambda f: f.id)
    assert ProfileReader(sqlite_store).fact("fact_proj01b3") == next(
        f for f in profile.facts if f.id == "fact_proj01b3"
    )


def test_store_without_index_marks_facts_not_embedded(profile: Profile) -> None:
    store = InMemoryStore()
    save_profile(store, profile)

    assert count_unsearchable(store) == len(profile.facts)


def test_only_search_text_is_ever_embedded(tmp_path: Path, profile: Profile) -> None:
    """The contact, preferences and every non-fact item never reach the embeddings model."""
    recorder = PrefixRecorder(FailingEmbeddings())
    store = open_store(connect(tmp_path / "db.sqlite"), recorder, dims=768)
    unconfirmed = [f.model_copy(update={"status": "proposed"}) for f in profile.facts]

    save_profile(store, profile.model_copy(update={"facts": unconfirmed}))
    store.put(("default", "daily"), "last", {"note": "a report"})

    assert recorder.texts == []


def test_failing_embeddings_still_store_the_fact(tmp_path: Path) -> None:
    store = open_store(connect(tmp_path / "db.sqlite"), FailingEmbeddings(), dims=768)

    put_fact(store, fact("fact_x", "Python backend"))

    assert ProfileReader(store).fact("fact_x") is not None
    assert store.get(("default", FACTS), "fact_x").value["embedded"] is False
    assert count_unsearchable(store) == 1


def test_editing_an_entry_refreshes_its_bullets(
    sqlite_store: SqliteStore, profile: Profile, raw: Callable
) -> None:
    save_profile(sqlite_store, profile)
    entry = next(f for f in profile.facts if f.id == "fact_proj02")

    put_fact(sqlite_store, entry.model_copy(update={"text": "Space Invaders game in C++"}))

    assert " | Space Invaders game in C++ | " in raw("fact_proj02b1")["search_text"]


# --- Ranked search ---


@pytest.mark.parametrize(("query", "target"), ACCEPTANCE.items())
def test_acceptance_queries_rank_their_entry_first(
    reader: ProfileReader, query: str, target: str
) -> None:
    hits = reader.search(query)

    assert family(hits[0].fact) == target
    assert hits[0].fact.kind != "skill"


def test_boost_on_acceptance_queries_is_known(reader: ProfileReader) -> None:
    """What the skill boost adds to each target's entry (D51: single words can match)."""
    entries = {f.id: f for f in reader.facts()}
    boosts = {q: _boost(q, entries[target], None) for q, target in ACCEPTANCE.items()}

    # "python" names Python; "c++" names C++; "sql", "database", "design" all name an
    # item of "SQL, Relational Database Design, ER Modeling".
    assert boosts == {
        "Python backend API job": pytest.approx(0.05),
        "C++ game developer": pytest.approx(0.05),
        "SQL database design role": pytest.approx(0.15),
    }


def test_boost_values() -> None:
    entry = fact("p", "Text to Scene", details={"tech": "Python, LangChain, FastAPI, MySql"})
    skill = Fact(kind="skill", text="FastAPI", evidence=EVIDENCE, status="confirmed")

    assert _boost("job", entry, None) == 0
    assert _boost("FastAPI developer", entry, None) == pytest.approx(0.05)
    assert _boost("Python FastAPI LangChain MySql", entry, None) == pytest.approx(0.15)
    assert _boost("FastAPI", skill, None) == pytest.approx(0.05)
    bullet = fact("b", "Built APIs", part_of="p")
    assert _boost("FastAPI", bullet, entry) == pytest.approx(0.05)


@pytest.mark.parametrize("store_kind", ["sqlite", "memory"])
def test_query_carries_the_embeddings_query_prefix(
    store_kind: str, tmp_path: Path, embeddings: Embeddings, profile: Profile
) -> None:
    recorder = PrefixRecorder(embeddings)
    if store_kind == "sqlite":
        store = open_store(connect(tmp_path / "db.sqlite"), recorder, dims=768)
    else:
        store = InMemoryStore(index={"embed": recorder, "dims": 768, "fields": ["search_text"]})
    save_profile(store, profile)

    ProfileReader(store).search("python")

    assert "Q: python" in recorder.texts


def test_kind_filter(reader: ProfileReader) -> None:
    hits = reader.search("python", limit=10, kind="skill")
    assert hits and {h.fact.kind for h in hits} == {"skill"}

    hits = reader.search("python", limit=20, kind=["project", "experience"])
    assert hits and {h.fact.kind for h in hits} <= {"project", "experience"}
    assert reader.search("python", kind=[]) == reader.search("python")


def test_scores_sorted_ties_by_id_and_limit(reader: ProfileReader) -> None:
    hits = reader.search("python", limit=8)

    assert len(hits) == 8
    assert [(-h.score, h.fact.id) for h in hits] == sorted((-h.score, h.fact.id) for h in hits)


def test_min_score_filters_after_all_boosts(reader: ProfileReader) -> None:
    every = reader.search("C++ game developer", limit=50)

    hits = reader.search("C++ game developer", limit=50, min_score=0.9)

    assert hits == [h for h in every if h.score >= 0.9]
    assert len(hits) < len(every) and family(hits[0].fact) == "fact_proj02"


@pytest.mark.parametrize(
    "kwargs", [{"query": " "}, {"limit": 0}, {"min_score": 3.0}, {"min_score": -2.0}]
)
def test_bad_arguments_raise(reader: ProfileReader, kwargs: dict) -> None:
    with pytest.raises(ValueError):
        reader.search(**{"query": "python", **kwargs})


def test_unreachable_embeddings_raise_search_unavailable(tmp_path: Path) -> None:
    store = open_store(connect(tmp_path / "db.sqlite"), FailingEmbeddings(), dims=768)

    with pytest.raises(SearchUnavailableError, match="unreachable"):
        ProfileReader(store).search("python")


# --- Rerank ---


def ranker(*ids: str) -> FakeChatModel:
    return FakeChatModel(messages=iter([tool_call("RerankOrder", {"ids": list(ids)})]))


def test_rerank_reorders_and_keeps_scores(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)
    plain = ProfileReader(sqlite_store).search("C++ game developer", limit=3)
    reversed_ids = [h.fact.id for h in reversed(plain)]

    hits = ProfileReader(sqlite_store, model=ranker(*reversed_ids)).search(
        "C++ game developer", limit=3, rerank=True
    )

    assert [h.fact.id for h in hits] == reversed_ids
    assert {h.fact.id: h.score for h in hits} == {h.fact.id: h.score for h in plain}


def test_rerank_drops_unknown_and_repeated_ids_and_keeps_the_rest(
    sqlite_store: SqliteStore, profile: Profile
) -> None:
    save_profile(sqlite_store, profile)
    plain = [h.fact.id for h in ProfileReader(sqlite_store).search("python", limit=4)]

    model = ranker(plain[2], "fact_made_up", plain[2], plain[1])
    hits = ProfileReader(sqlite_store, model=model).search("python", limit=4, rerank=True)

    assert [h.fact.id for h in hits] == [plain[2], plain[1], plain[0], plain[3]]


def test_failing_rerank_keeps_the_search_order(reader: ProfileReader) -> None:
    broken = FakeChatModel(messages=iter([]))  # raises on the first call
    plain = reader.search("python", limit=4)

    reader._model = broken
    assert reader.search("python", limit=4, rerank=True) == plain


def test_no_rerank_means_no_model_call(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)
    script = iter([tool_call("RerankOrder", {"ids": []})])

    ProfileReader(sqlite_store, model=FakeChatModel(messages=script)).search("python")

    assert next(script, None) is not None  # the scripted reply was never taken


# --- No leaks (hard rule) ---


@pytest.mark.parametrize("rerank", [False, True])
def test_search_never_returns_unconfirmed_facts(
    sqlite_store: SqliteStore, profile: Profile, rerank: bool
) -> None:
    save_profile(sqlite_store, profile)
    put_fact(sqlite_store, fact("fact_prop", "C++ game engine", status="proposed"))
    put_fact(sqlite_store, fact("fact_rej", "C++ game engine", status="rejected"))
    put_fact(sqlite_store, fact("fact_open_entry", "C++ game studio", status="proposed"))
    put_fact(sqlite_store, fact("fact_orphan", "C++ game loop", part_of="fact_open_entry"))
    hidden = ["fact_prop", "fact_rej", "fact_open_entry", "fact_orphan"]
    model = ranker(*hidden)

    hits = ProfileReader(sqlite_store, model=model).search("C++ game", limit=60, rerank=rerank)

    assert hits
    assert set(hidden).isdisjoint(h.fact.id for h in hits)


# --- facts_for_skill ---


@pytest.mark.parametrize(
    ("a", "b", "match"),
    [
        ("Node", "Node.js", True),
        ("C++", "C/C++", True),
        ("C", "C/C++", True),
        ("Spring", "Spring Boot", True),
        ("Java", "JavaScript", False),
        ("fastapi", "FastAPI", True),
        ("", "Python", False),
        ("Node.js", "JS", False),  # one way: a short item is no proof of a longer name
        ("C/C++", "C++", False),
    ],
)
def test_skills_match(a: str, b: str, match: bool) -> None:
    assert skills_match(a, b) is match


def test_facts_for_skill_gives_skill_then_proof_then_entries(reader: ProfileReader) -> None:
    ids = [f.id for f in reader.facts_for_skill("FastAPI")]

    assert ids == ["fact_skill_fastapi", "fact_proj01"]


def test_facts_for_skill_cpp(reader: ProfileReader) -> None:
    ids = [f.id for f in reader.facts_for_skill("C++")]

    assert ids[0] == "fact_skill_c_c"
    assert "fact_proj02" in ids


def test_facts_for_skill_keeps_java_apart(reader: ProfileReader) -> None:
    ids = [f.id for f in reader.facts_for_skill("Java")]

    assert ids == ["fact_skill_java"]
    assert [f.id for f in reader.facts_for_skill("Node")] == ["fact_skill_node_js"]


@pytest.mark.parametrize("name", ["Node.js", "Express.js"])
def test_a_short_tech_item_is_no_proof(reader: ProfileReader, name: str) -> None:
    """Text to Scene's tech says "JS"; that does not prove Node.js or Express.js."""
    assert "fact_proj01" not in [f.id for f in reader.facts_for_skill(name)]


def test_facts_for_skill_hides_unconfirmed(sqlite_store: SqliteStore, profile: Profile) -> None:
    save_profile(sqlite_store, profile)
    put_fact(
        sqlite_store, fact("fact_prop", "Go service", status="proposed", details={"tech": "Go"})
    )
    put_fact(
        sqlite_store,
        Fact(id="fact_go", kind="skill", text="Go", evidence=EVIDENCE, status="proposed"),
    )

    assert ProfileReader(sqlite_store).facts_for_skill("Go") == []


# --- count_unsearchable and reindex_facts ---


def test_reindex_embeds_old_facts_and_is_idempotent(
    tmp_path: Path, embeddings: Embeddings, profile: Profile
) -> None:
    path = tmp_path / "db.sqlite"
    save_profile(open_store(connect(path)), profile)  # V-006 style: no index
    store = open_store(connect(path), embeddings, dims=768)
    assert count_unsearchable(store) == len(profile.facts)

    first = reindex_facts(store)
    second = reindex_facts(store)

    assert first == ReindexCounts(embedded=len(profile.facts), up_to_date=0, failed=0)
    assert second == ReindexCounts(embedded=0, up_to_date=len(profile.facts), failed=0)
    assert count_unsearchable(store) == 0
    assert family(ProfileReader(store).search("C++ game developer")[0].fact) == "fact_proj02"


def test_reindex_finds_stale_search_text_and_redoes_all(
    sqlite_store: SqliteStore, profile: Profile, raw: Callable
) -> None:
    save_profile(sqlite_store, profile)
    value = raw("fact_proj02b1")
    sqlite_store.put(
        ("default", FACTS), "fact_proj02b1", {**value, "search_text": "old"}, index=False
    )

    assert reindex_facts(sqlite_store).embedded == 1
    assert reindex_facts(sqlite_store, everything=True).embedded == len(profile.facts)


def test_reindex_counts_failures(tmp_path: Path, profile: Profile) -> None:
    store = open_store(connect(tmp_path / "db.sqlite"), FailingEmbeddings(), dims=768)
    save_profile(store, profile)

    assert reindex_facts(store) == ReindexCounts(0, 0, len(profile.facts))


# --- Repo names, words and typos (V-011, D57) ---


class SameEmbeddings(Embeddings):
    """Every text gets the same vector, so only the boosts can rank (similarity 1.0)."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


def _same_reader(*facts: Fact) -> ProfileReader:
    store = InMemoryStore(index={"embed": SameEmbeddings(), "dims": 2, "fields": ["search_text"]})
    for one in facts:
        put_fact(store, one)
    return ProfileReader(store)


MATRIX = fact(
    "p_matrix",
    "A reproducible Hyprland desktop for Arch Linux.",
    details={"link": "https://github.com/hafiz-own/matrix"},
)
MATRIX_BULLET = fact(
    "p_matrix_b1", "One command installs packages and dotfiles.", part_of="p_matrix"
)
PORTAL = fact(
    "p_portal", "A grades site for students.", details={"link": "https://github.com/x/dsa_portal"}
)
TEACHING = fact("p_teach", "Taught programming fundamentals to matric students.")


def test_search_text_adds_the_github_repo_name_and_bullets_inherit_it() -> None:
    bullet = fact("p_portal_b1", "Shows grades.", part_of="p_portal")

    assert search_text(PORTAL, None).endswith(" | repo: dsa portal")
    assert search_text(bullet, PORTAL).endswith(" | repo: dsa portal")
    git = fact("g", "Tool", details={"link": "https://github.com/x/my-tool.git"})
    assert search_text(git, None) == "Tool | repo: my tool"


@pytest.mark.parametrize(
    "link", ["https://hafiz.dev/matrix", "https://github.com/hafiz-own", "", None]
)
def test_search_text_ignores_non_github_and_missing_links(link: str | None) -> None:
    details = {"link": link} if link is not None else {}

    assert search_text(fact("f", "A site", details=details), None) == "A site"


def test_query_words_drop_short_and_stop_words() -> None:
    assert query_words("The C++ game developer job in AI") == ["c++", "game"]
    assert query_words("a job") == []


def test_text_words_keep_cpp_and_csharp_whole() -> None:
    assert text_words("Built in C++ and C#, Node.js") == {
        "built",
        "in",
        "c++",
        "and",
        "c#",
        "node",
        "js",
    }


def test_word_matches_exact_and_typo_only_when_absent_everywhere() -> None:
    matrix, teaching = text_words("repo: matrix"), text_words("matric students")
    vocabulary = matrix | teaching

    assert word_matches(["matrix"], matrix, vocabulary) == 1
    assert word_matches(["matrix"], teaching, vocabulary) == 0  # matrix exists: no drift
    assert word_matches(["matirx"], matrix, vocabulary) == 1  # a swap is one edit
    assert word_matches(["reakt"], text_words("react"), text_words("react")) == 0  # 5 letters
    assert word_matches(["native"], text_words("active"), text_words("active")) == 0  # 2 edits


def test_exact_word_ranks_its_fact_first() -> None:
    reader = _same_reader(MATRIX, MATRIX_BULLET, TEACHING)

    hits = reader.search("dotfiles")

    assert hits[0].fact.id == "p_matrix_b1"
    assert hits[0].score == pytest.approx(1.0 + WORD_BOOST)


def test_repo_name_query_ranks_that_repo_first() -> None:
    reader = _same_reader(MATRIX, MATRIX_BULLET, TEACHING, PORTAL)

    assert {h.fact.id for h in reader.search("matrix")[:2]} == {"p_matrix", "p_matrix_b1"}
    assert reader.search("portal")[0].fact.id == "p_portal"
    assert reader.search("matirx")[0].fact.id in {"p_matrix", "p_matrix_b1"}


class TargetEmbeddings(Embeddings):
    """Texts holding "target" sit at cosine 0.95 from the query; every other text at 1.0."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.95, 0.31] if "target" in t else [1.0, 0.0] for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


def test_a_word_match_far_down_the_vector_order_still_ranks_first() -> None:
    """Live, "dotfiles" missed: its bullet was not among the 15 nearest facts (V-011)."""
    store = InMemoryStore(index={"embed": TargetEmbeddings(), "dims": 2, "fields": ["search_text"]})
    for n in range(20):
        put_fact(store, fact(f"p_filler{n:02}", f"Filler project number {n}"))
    put_fact(store, fact("p_target", "A target setup with dotfiles"))

    hits = ProfileReader(store).search("dotfiles")

    assert hits[0].fact.id == "p_target"
    assert hits[0].score == pytest.approx(0.95 + WORD_BOOST, abs=0.01)


def test_word_boost_is_capped() -> None:
    many = fact("p_many", "alpha beta gamma delta")
    reader = _same_reader(many)

    [hit] = reader.search("alpha beta gamma delta")

    assert hit.score == pytest.approx(1.0 + MAX_WORD_BOOST)


@pytest.mark.parametrize(
    ("query", "similarity", "close"),
    [
        ("kubernetes", 0.55, False),  # no word, low similarity: nothing on the subject
        ("kubernetes", 0.75, True),  # no word, but close in meaning
        ("dotfiles", 0.40, True),  # a word matches, however low the similarity
    ],
)
def test_no_close_match_needs_no_word_and_low_similarity(
    query: str, similarity: float, close: bool
) -> None:
    reader = _same_reader(MATRIX, MATRIX_BULLET)
    top = reader.search(query)[0]
    boosts = top.score - 1.0  # the same vector everywhere gives similarity 1.0

    hit = FactHit(fact=top.fact, score=similarity + boosts)

    assert reader.no_close_match(query, [hit]) is not close
    assert reader.no_close_match(query, []) is True


def test_count_unsearchable_counts_outdated_search_text_and_reindex_clears_it(
    sqlite_store: SqliteStore,
) -> None:
    put_fact(sqlite_store, PORTAL)
    item = sqlite_store.get(("default", FACTS), "p_portal")
    old = {**item.value, "search_text": "A grades site for students."}  # before V-011
    sqlite_store.put(("default", FACTS), "p_portal", old, index=False)

    assert count_unsearchable(sqlite_store) == 1
    assert reindex_facts(sqlite_store).embedded == 1
    assert count_unsearchable(sqlite_store) == 0
