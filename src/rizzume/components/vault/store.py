"""Which store the vault's plain-Python functions use when the caller gives none."""

from langgraph.store.base import BaseStore

from rizzume.config import StorageSettings
from rizzume.storage import connect, open_store


def resolve_store(store: BaseStore | None) -> BaseStore:
    """`store`, or the Foundation store in the data folder."""
    return store if store is not None else open_store(connect(StorageSettings().db_path))
