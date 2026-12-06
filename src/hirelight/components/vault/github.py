"""The vault's GitHub helpers: which repos to read, batches and their combined text (V-005, D49).

Plain Python, no model. The checklist's ticks are saved in the store under
`(user_id, "github")`, never in `hirelight.toml`, so private repo names stay out of git.
"""

import hashlib
from collections.abc import Iterable

from langgraph.store.base import BaseStore

from hirelight.connectors.github import RepoListing
from hirelight.contracts import SkippedFile, SourceDocument

BATCH_SIZE = 8
# 278,360 tokens / 13 repos in the manual run (5 Dec 2026), rounded up; bitbyte approved.
TOKENS_PER_REPO = 21_500
TICKS = "github"
SEPARATOR = "=" * 40
FORK_REASON = "fork; forks are not read"


def load_ticks(store: BaseStore, user_id: str) -> dict | None:
    """The last confirmed checklist: `{"login", "ticked", "seen"}`, or `None`."""
    item = store.get((user_id, TICKS), "ticks")
    return item.value if item else None


def save_ticks(
    store: BaseStore, user_id: str, login: str, ticked: Iterable[str], seen: Iterable[str]
) -> None:
    """Save the confirmed ticks and every repo listed then (`seen` tells new repos apart)."""
    value = {"login": login, "ticked": sorted(ticked), "seen": sorted(seen)}
    store.put((user_id, TICKS), "ticks", value)


def starting_ticks(listings: list[RepoListing], saved: dict | None) -> set[str]:
    """Full names ticked when the checklist opens.

    With nothing saved: public non-forks. Otherwise the saved ticks plus public non-forks
    new since then. Never a fork, never a repo no longer listed.
    """
    readable = {r.full_name for r in listings if not r.fork}
    public = {r.full_name for r in listings if not r.fork and not r.private}
    if saved is None:
        return public
    return (set(saved["ticked"]) & readable) | (public - set(saved["seen"]))


def forks(listings: list[RepoListing]) -> list[SkippedFile]:
    """Every fork, as a skipped item: forks are never read (D49)."""
    return [
        SkippedFile(uri=f"https://github.com/{r.full_name}", reason=FORK_REASON)
        for r in listings
        if r.fork
    ]


def batches(documents: list[SourceDocument]) -> list[list[SourceDocument]]:
    """Repos sorted by name ignoring case, so variants sit together, in chunks of 8."""
    ordered = sorted(documents, key=lambda d: d.name.casefold())
    return [ordered[i : i + BATCH_SIZE] for i in range(0, len(ordered), BATCH_SIZE)]


def _short(document: SourceDocument) -> str:
    return document.name.split("/")[-1]


def combine(batch: list[SourceDocument], login: str) -> SourceDocument:
    """One document for a batch: the repo texts joined by a line of `=`."""
    text = f"\n{SEPARATOR}\n".join(d.text for d in batch)
    return SourceDocument(
        connector="github",
        name=f"github: {login} ({_short(batch[0])}..{_short(batch[-1])})",
        uri=f"https://github.com/{login}",
        media_type="text/markdown",
        text=text,
        metadata={
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "repos": ",".join(d.name for d in batch),
        },
    )


def _value(document: SourceDocument, key: str) -> str:
    """The value of a code-built `<repo> <key>: ` line."""
    prefix = f"{_short(document)} {key}: "
    lines = document.text.splitlines()
    return next((line.removeprefix(prefix) for line in lines if line.startswith(prefix)), "")


def _readme_size(document: SourceDocument) -> str:
    _, found, rest = document.text.partition(f"\n{_short(document)} README (")
    return f"{len(rest.partition(chr(10))[2]):,} characters" if found else "none"


def index_lines(batch: list[SourceDocument]) -> list[str]:
    """One line per repo of `combine(batch)`: its line range and key values, no README text."""
    lines, start = [], 1
    for document in batch:
        end = start + document.text.count("\n")
        lines.append(
            f"- {document.name}: lines {start}-{end}; "
            f"description: {_value(document, 'description')}; "
            f"languages: {_value(document, 'languages')}; "
            f"commits: {_value(document, 'commits')}; README {_readme_size(document)}"
        )
        start = end + 2  # the separator line
    return lines
