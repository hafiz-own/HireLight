"""Opening the database, the checkpointer and the storage settings."""

from pathlib import Path
from typing import TypedDict

import pytest
from langgraph.graph import END, START, StateGraph

from hirelight.config import StorageSettings
from hirelight.storage import connect, open_checkpointer


class CounterState(TypedDict):
    count: int


def test_connect_creates_missing_folder(tmp_path: Path) -> None:
    db_path = tmp_path / "new" / "folder" / "hirelight.db"

    connect(db_path).execute("SELECT 1")

    assert db_path.exists()


def test_checkpointer_saves_and_loads(tmp_path: Path) -> None:
    builder = StateGraph(CounterState)
    builder.add_node("increment", lambda state: {"count": state["count"] + 1})
    builder.add_edge(START, "increment")
    builder.add_edge("increment", END)
    graph = builder.compile(checkpointer=open_checkpointer(connect(tmp_path / "hirelight.db")))
    config = {"configurable": {"thread_id": "thread-1"}}

    graph.invoke({"count": 1}, config)

    assert graph.get_state(config).values == {"count": 2}


def test_storage_settings_read_data_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HIRELIGHT_DATA_DIR", str(tmp_path))

    settings = StorageSettings(_env_file=None)

    assert settings.db_path == tmp_path / "hirelight.db"
