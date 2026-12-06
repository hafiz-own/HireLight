"""One vault run at a time: a lock in the data folder (V-006, D50).

Ingests, syncs and the daily check all write the same store. A second run steps aside
instead of clashing. The OS frees the lock when a process dies, so a crash never leaves
a stale one.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None  # shortcut: no lock on Windows; add msvcrt.locking if a Windows user needs it

BUSY = "another vault run is in progress"
POLL_SECONDS = 0.1

# Paths this process holds: `sync` calls `ingest_github`, and both take the lock. Two
# `flock`s on separate descriptors clash even inside one process.
_held: set[Path] = set()
# shortcut: per process, not per thread, so a `file_proposal` in the same process as a run
# skips the lock; make `_held` thread-local before the Orchestrator files from request threads.


class VaultBusy(RuntimeError):
    """Another vault run holds the lock."""


@contextmanager
def vault_lock(data_dir: Path, wait: float = 0) -> Iterator[None]:
    """Hold `data_dir/vault/run.lock` for the block, or raise `VaultBusy`.

    With `wait`, keep trying for that many seconds first (filing a proposal, V-007);
    runs use no wait, so a second run steps aside at once (V-006).
    """
    path = (data_dir / "vault" / "run.lock").resolve()
    if path in _held or fcntl is None:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        _acquire(handle, wait)
        _held.add(path)
        try:
            yield
        finally:
            _held.discard(path)
            fcntl.flock(handle, fcntl.LOCK_UN)


def _acquire(handle: IO[str], wait: float) -> None:
    """Take the lock on `handle`, retrying every `POLL_SECONDS` for up to `wait` seconds."""
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise VaultBusy(BUSY) from None
            time.sleep(POLL_SECONDS)
