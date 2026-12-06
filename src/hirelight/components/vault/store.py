"""Which store the vault's plain-Python functions use when the caller gives none."""

from pathlib import Path

from langgraph.store.base import BaseStore

from hirelight.config import EmbeddingSettings, StorageSettings
from hirelight.llm import get_embeddings
from hirelight.storage import connect, open_store


def open_vault_store(db_path: Path) -> BaseStore:
    """The Foundation store at `db_path`, with embeddings so confirmed facts are searchable.

    Building the embeddings model sends nothing; only embedding a fact or a query does.
    """
    settings = EmbeddingSettings()
    return open_store(connect(db_path), get_embeddings(settings), settings.embeddings_dims)


def resolve_store(store: BaseStore | None) -> BaseStore:
    """`store`, or the Foundation store in the data folder."""
    return store if store is not None else open_vault_store(StorageSettings().db_path)
