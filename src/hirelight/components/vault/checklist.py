"""The repo checklist of `vault ingest github`: its lines, flips and cost line (V-005, D49).

Plain text over Typer prompts; the Orchestrator UI replaces it later. Nothing here fetches
repo contents, so cancelling the checklist sends nothing to GitHub beyond the listing.
"""

from langgraph.store.base import BaseStore

from hirelight.components.vault.api import SOURCES
from hirelight.connectors.github import RepoListing


def parse_flips(line: str, count: int) -> set[int] | str:
    """`"3 7-9"` as 1-based numbers, or a line saying what is wrong."""
    numbers: set[int] = set()
    for part in line.replace(",", " ").split():
        start, dash, end = part.partition("-")
        if not start.isdigit() or (dash and not end.isdigit()):
            return f"Not a number or range: {part}"
        low, high = int(start), int(end) if dash else int(start)
        if not 1 <= low <= high <= count:
            return f"Number out of range (1-{count}): {part}"
        numbers |= set(range(low, high + 1))
    return numbers


def checklist_lines(listings: list[RepoListing], ticked: set[str]) -> list[str]:
    """`N. [x] name  language  last push  private`; a fork is `N. skipped: fork  name`."""
    lines = []
    for number, repo in enumerate(listings, start=1):
        if repo.fork:
            lines.append(f"{number:>3}. skipped: fork  {repo.name}")
            continue
        mark = "x" if repo.full_name in ticked else " "
        pushed = (repo.pushed_at or "-")[:10]
        private = "  private" if repo.private else ""
        lines.append(
            f"{number:>3}. [{mark}] {repo.name}  {repo.language or '-'}  {pushed}{private}"
        )
    return lines


def probably_unchanged(
    store: BaseStore, user_id: str, listings: list[RepoListing], ticked: set[str]
) -> int:
    """Ticked repos whose last push matches the one recorded when they were last read.

    Only a guess, from the listing alone; the real skip after fetching is the hash check.
    A push that only adds commits counts as changed here but is skipped (V-006), so the
    guess can only overstate the cost.
    """
    return sum(
        bool(
            store.search(
                (user_id, SOURCES),
                filter={"uri": f"https://github.com/{r.full_name}", "pushed_at": r.pushed_at},
                limit=1,
            )
        )
        for r in listings
        if r.full_name in ticked and r.pushed_at
    )


def cost_line(ticked: int, unchanged: int, per_repo: int) -> str:
    """How many repos are ticked, how many will be skipped, and the estimated tokens."""
    estimate = (ticked - unchanged) * per_repo
    return (
        f"{ticked} repos ticked, {unchanged} probably unchanged (skipped), "
        f"about {estimate:,} tokens"
    )
