"""One vault run at a time: a lock in the data folder (V-006, D50).

Ingests, syncs and the daily check all write the same store. A second run steps aside
instead of clashing. The OS frees the lock when a process dies, so a crash never leaves
a stale one.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None  # shortcut: no lock on Windows; add msvcrt.locking if a Windows user needs it

BUSY = "another vault run is in progress"

# Paths this process holds: `sync` calls `ingest_github`, and both take the lock. Two
# `flock`s on separate descriptors clash even inside one process.
_held: set[Path] = set()


class VaultBusy(RuntimeError):
    """Another vault run holds the lock."""


@contextmanager
def vault_lock(data_dir: Path) -> Iterator[None]:
    """Hold `data_dir/vault/run.lock` for the block, or raise `VaultBusy` at once."""
    path = (data_dir / "vault" / "run.lock").resolve()
    if path in _held or fcntl is None:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise VaultBusy(BUSY) from None
        _held.add(path)
        try:
            yield
        finally:
            _held.discard(path)
            fcntl.flock(handle, fcntl.LOCK_UN)
