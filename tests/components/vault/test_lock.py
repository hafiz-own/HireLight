"""One vault run at a time (V-006, D50): a second run steps aside before any work."""

import fcntl
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.api import VaultBusy, ingest, ingest_github, sync
from hirelight.components.vault.lock import vault_lock
from hirelight.config import AppSettings


@pytest.fixture
def held(tmp_path: Path) -> Iterator[None]:
    """Another process's lock: a separate descriptor holding `run.lock`."""
    path = tmp_path / "vault" / "run.lock"
    path.parent.mkdir(parents=True)
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


@pytest.mark.parametrize("run", ["ingest", "ingest_github", "sync"])
def test_a_held_lock_stops_every_run_before_any_work(
    run: str,
    held: None,
    tmp_path: Path,
    store: InMemoryStore,
    github_replay: Callable,
    scripted: Callable,
) -> None:
    connector, transport = github_replay()
    model, script = scripted()
    common = {"store": store, "data_dir": tmp_path, "model": model, "settings": AppSettings()}
    calls = {
        "ingest": lambda: ingest(tmp_path, **common),
        "ingest_github": lambda: ingest_github(connector=connector, **common),
        "sync": lambda: sync(connector=connector, **common),
    }

    with pytest.raises(VaultBusy, match="another vault run is in progress"):
        calls[run]()

    assert transport.requests == [] and script.calls == 0


def test_the_lock_is_re_entrant_in_one_process(tmp_path: Path) -> None:
    with vault_lock(tmp_path), vault_lock(tmp_path):
        pass


def test_the_lock_is_free_after_the_holder_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError), vault_lock(tmp_path):
        raise ValueError

    path = tmp_path / "vault" / "run.lock"
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)  # would raise if still held


def test_wait_gets_the_lock_once_it_is_freed(tmp_path: Path) -> None:
    path = tmp_path / "vault" / "run.lock"
    path.parent.mkdir(parents=True)
    handle = path.open("a")
    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    threading.Timer(0.2, handle.close).start()  # closing frees the lock

    with vault_lock(tmp_path, wait=5):
        pass


def test_wait_gives_up_after_its_time(held: None, tmp_path: Path) -> None:
    started = time.monotonic()

    with pytest.raises(VaultBusy), vault_lock(tmp_path, wait=0.3):
        pass

    assert 0.3 <= time.monotonic() - started < 2
