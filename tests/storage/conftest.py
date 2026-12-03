"""Shared helpers for storage tests: a fake embedding and bitbyte's profile fixture."""

from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings
from langgraph.store.sqlite import SqliteStore

from rizzume.contracts import Profile
from rizzume.storage import connect, open_store

PROFILE_FIXTURE = Path(__file__).parents[2] / "fixtures" / "contracts" / "profile.json"


class KeywordEmbeddings(Embeddings):
    """Offline stand-in for a real embeddings model: one dimension per keyword.

    Texts sharing keywords get similar vectors, which is enough to test ranking. Texts with
    no keyword use a last dimension of their own, so they never look similar to a query.
    """

    WORDS = ("python", "fastapi", "langchain", "backend", "c++", "game", "sql", "teaching")
    DIMS = len(WORDS) + 1

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        lowered = text.lower()
        vector = [float(word in lowered) for word in self.WORDS]
        return [*vector, 0.0 if any(vector) else 1.0]


@pytest.fixture
def embeddings() -> KeywordEmbeddings:
    return KeywordEmbeddings()


@pytest.fixture
def profile_path() -> Path:
    """Path of bitbyte's profile fixture."""
    return PROFILE_FIXTURE


@pytest.fixture
def profile() -> Profile:
    """bitbyte's real profile (D32), 57 confirmed facts."""
    return Profile.model_validate_json(PROFILE_FIXTURE.read_text())


@pytest.fixture
def sqlite_store(tmp_path: Path, embeddings: KeywordEmbeddings) -> SqliteStore:
    """A SQLite store in a temporary folder, with semantic search."""
    return open_store(connect(tmp_path / "rizzume.db"), embeddings, dims=KeywordEmbeddings.DIMS)
