"""V-007: review embeds what it confirms, `reindex`, `reader()` and the warning line (D51)."""

import fcntl
from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings
from langgraph.store.base import BaseStore
from langgraph.store.sqlite import SqliteStore

from hirelight.components.vault.api import (
    ReindexCounts,
    VaultBusy,
    confirm,
    edit,
    reader,
    reindex,
    unsearchable_line,
)
from hirelight.components.vault.review import FactEdit
from hirelight.contracts import Evidence, Fact
from hirelight.storage import connect, open_store, put_fact

EVIDENCE = [Evidence(source_type="cv", source_ref="cv.tex", quote="Space Invaders")]


class FailingEmbeddings(Embeddings):
    """An embeddings model whose server is down."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise ConnectionError("ollama not running")

    def embed_query(self, text: str) -> list[float]:
        raise ConnectionError("ollama not running")


def seed(store: BaseStore) -> None:
    """A proposed C++ game entry with one proposed bullet."""
    put_fact(store, Fact(id="fact_e", kind="project", text="Space Invaders", evidence=EVIDENCE))
    bullet = Fact(
        id="fact_e1",
        kind="project",
        text="Built a 2D shooter with a game loop",
        part_of="fact_e",
        details={"tech": "C++"},
        evidence=EVIDENCE,
    )
    put_fact(store, bullet)


def search_ids(store: BaseStore, query: str) -> list[str]:
    return [hit.fact.id for hit in reader(store=store).search(query, limit=10)]


def test_confirming_makes_facts_searchable(sqlite_store: SqliteStore) -> None:
    seed(sqlite_store)
    assert search_ids(sqlite_store, "C++ game") == []

    confirm("fact_e", store=sqlite_store)
    confirm("fact_e1", store=sqlite_store)

    assert search_ids(sqlite_store, "C++ game")[0] == "fact_e1"
    assert unsearchable_line(sqlite_store) is None


def test_editing_an_entry_reembeds_its_bullets(sqlite_store: SqliteStore) -> None:
    seed(sqlite_store)
    confirm("fact_e", store=sqlite_store)
    confirm("fact_e1", store=sqlite_store)

    edit("fact_e", FactEdit(text="Space Invaders in Python"), store=sqlite_store)

    value = sqlite_store.get(("default", "facts"), "fact_e1").value
    assert " | Space Invaders in Python" in value["search_text"]
    assert "fact_e1" in search_ids(sqlite_store, "python")


def test_confirm_works_when_embeddings_are_down(tmp_path: Path) -> None:
    store = open_store(connect(tmp_path / "db.sqlite"), FailingEmbeddings(), dims=768)
    seed(store)

    assert confirm("fact_e", store=store).status == "confirmed"

    assert unsearchable_line(store) == (
        '1 fact is not searchable yet (or out of date): start Ollama, then run "vault reindex"'
    )


def test_reindex_embeds_old_facts_once(tmp_path: Path, embeddings: Embeddings) -> None:
    path = tmp_path / "hirelight.db"
    old = open_store(connect(path))  # confirmed before V-007: no embeddings model
    seed(old)
    confirm("fact_e", store=old)
    confirm("fact_e1", store=old)
    store = open_store(connect(path), embeddings, dims=768)
    assert unsearchable_line(store) == (
        '2 facts are not searchable yet (or out of date): start Ollama, then run "vault reindex"'
    )

    assert reindex(store=store, data_dir=tmp_path) == ReindexCounts(2, 0, 0)
    assert reindex(store=store, data_dir=tmp_path) == ReindexCounts(0, 2, 0)
    assert reindex(everything=True, store=store, data_dir=tmp_path) == ReindexCounts(2, 0, 0)
    assert search_ids(store, "C++ game")[0] == "fact_e1"


def test_reader_opens_the_vault_store(tmp_path: Path) -> None:
    """With no store given, `reader()` opens the data folder's store with embeddings."""
    store = open_store(connect(tmp_path / "hirelight.db"))  # confirmed before V-007
    seed(store)
    confirm("fact_e", store=store)
    assert reader(data_dir=tmp_path).search("Space Invaders") == []

    reindex(data_dir=tmp_path)

    hits = reader(data_dir=tmp_path).search("Space Invaders")
    assert [hit.fact.id for hit in hits] == ["fact_e"]


def test_reindex_steps_aside_when_busy(tmp_path: Path, sqlite_store: SqliteStore) -> None:
    """Another holder of the lock makes `reindex` step aside before any work."""
    path = tmp_path / "vault" / "run.lock"
    path.parent.mkdir(parents=True)
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(VaultBusy):
            reindex(store=sqlite_store, data_dir=tmp_path)
