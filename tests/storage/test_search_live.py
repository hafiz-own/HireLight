"""Live: the V-007 acceptance queries on real Ollama nomic-embed-text (D51 answer 4).

Run once at the end of the spec, with Ollama at localhost:11434:
`LLM_MODEL_CHEAP=cx/gpt-5.6-luna uv run pytest -m live tests/storage/test_search_live.py -s`.
The rerank case also calls the pinned `cheap` model through OmniRoute.
"""

from pathlib import Path

import pytest
from langchain_core.callbacks import get_usage_metadata_callback

from hirelight.config import EmbeddingSettings
from hirelight.contracts import Profile
from hirelight.llm import get_embeddings
from hirelight.storage import ProfileReader, connect, open_store, save_profile

pytestmark = pytest.mark.live

ACCEPTANCE = {
    "Python backend API job": "fact_proj01",  # Text to Scene Generator
    "C++ game developer": "fact_proj02",  # Space Invaders
    "SQL database design role": "fact_proj04",  # Inventory Management System
}


@pytest.fixture(scope="module")
def reader(tmp_path_factory: pytest.TempPathFactory) -> ProfileReader:
    """bitbyte's real profile in a SQLite store embedded by the real model."""
    settings = EmbeddingSettings()
    path = tmp_path_factory.mktemp("live") / "hirelight.db"
    store = open_store(connect(path), get_embeddings(settings), settings.embeddings_dims)
    profile = Profile.model_validate_json(
        (Path(__file__).parents[2] / "fixtures" / "contracts" / "profile.json").read_text()
    )
    save_profile(store, profile)
    return ProfileReader(store)


def _show(query: str, hits: list) -> None:
    print(f"\n{query}")
    for rank, hit in enumerate(hits, start=1):
        print(
            f"  {rank}  {hit.score:.4f}  {hit.fact.kind:<10} {hit.fact.id:<26} {hit.fact.text[:60]}"
        )


@pytest.mark.parametrize(("query", "target"), ACCEPTANCE.items())
def test_acceptance_query_ranks_its_entry_first(
    reader: ProfileReader, query: str, target: str
) -> None:
    hits = reader.search(query, limit=5)
    _show(query, hits)

    assert (hits[0].fact.part_of or hits[0].fact.id) == target


@pytest.mark.parametrize(("query", "target"), ACCEPTANCE.items())
def test_rerank_keeps_the_target_first(reader: ProfileReader, query: str, target: str) -> None:
    with get_usage_metadata_callback() as usage:
        hits = reader.search(query, limit=5, rerank=True)
    _show(f"{query} (rerank)", hits)
    print(f"  tokens: {usage.usage_metadata}")

    assert usage.usage_metadata, "the rerank made no model call"
    assert (hits[0].fact.part_of or hits[0].fact.id) == target
