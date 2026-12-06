"""Storage: the LangGraph store, SQLite tables and the shared `ProfileReader`."""

from hirelight.storage.db import connect, open_checkpointer, open_store
from hirelight.storage.jobs import JobStore
from hirelight.storage.profile import (
    ProfileNotFoundError,
    ProfileReader,
    ReindexCounts,
    SearchUnavailableError,
    count_unsearchable,
    delete_fact,
    get_contact,
    get_preferences,
    load_facts,
    load_profile,
    load_questions,
    put_contact,
    put_fact,
    put_preferences,
    put_question,
    reindex_facts,
    save_profile,
)

__all__ = [
    "JobStore",
    "ProfileNotFoundError",
    "ProfileReader",
    "ReindexCounts",
    "SearchUnavailableError",
    "connect",
    "count_unsearchable",
    "delete_fact",
    "get_contact",
    "get_preferences",
    "load_facts",
    "load_profile",
    "load_questions",
    "open_checkpointer",
    "open_store",
    "put_contact",
    "put_fact",
    "put_preferences",
    "put_question",
    "reindex_facts",
    "save_profile",
]
