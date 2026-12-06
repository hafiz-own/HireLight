"""Opening the SQLite database, the LangGraph store and the checkpointer."""

import sqlite3
from pathlib import Path

from langchain_core.embeddings import Embeddings
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore


def connect(path: Path | str) -> sqlite3.Connection:
    """Open (and create if needed) a SQLite database, ready for the LangGraph SQLite classes."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # Autocommit and cross-thread use are what SqliteStore and SqliteSaver expect.
    return sqlite3.connect(path, check_same_thread=False, isolation_level=None)


def open_store(
    conn: sqlite3.Connection, embeddings: Embeddings | None = None, dims: int = 768
) -> SqliteStore:
    """Open the LangGraph store. With `embeddings`, confirmed facts can be searched by meaning.

    Only an item's `search_text` is embedded, so the contact and every other item never go
    to the embeddings model. `SqliteStore` names this key `text_fields` (`InMemoryStore`:
    `fields`); with no match it would embed every item whole.
    """
    index = (
        {"embed": embeddings, "dims": dims, "text_fields": ["search_text"]} if embeddings else None
    )
    store = SqliteStore(conn, index=index)
    store.setup()
    return store


def open_checkpointer(conn: sqlite3.Connection) -> SqliteSaver:
    """Open the checkpointer that saves agent threads."""
    checkpointer = SqliteSaver(conn)
    checkpointer.setup()
    return checkpointer
