"""The vault's GitHub helpers: starting ticks, batches, the combined text and its index."""

from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.github import (
    batches,
    combine,
    forks,
    index_lines,
    load_ticks,
    save_ticks,
    starting_ticks,
)
from hirelight.connectors.github import RepoListing
from hirelight.contracts import SourceDocument


def _listing(name: str, *, private: bool = False, fork: bool = False) -> RepoListing:
    return RepoListing(
        name, f"me/{name}", private, fork, False, "Python", "2025-01-01T00:00:00Z", None, "main"
    )


LISTINGS = [_listing("pub"), _listing("secret", private=True), _listing("copy", fork=True)]


def _document(name: str, readme: str | None = "Hello") -> SourceDocument:
    lines = [
        f"Repository: me/{name}",
        f"{name} description: A {name} tool",
        f"{name} languages: Python 100%",
        f"{name} commits: 2 on main, first 2025-01-01, last 2025-01-02",
    ]
    lines += [f"{name} README (README.md):", readme] if readme else [f"{name} README: (none)"]
    return SourceDocument(
        connector="github",
        name=f"me/{name}",
        uri=f"https://github.com/me/{name}",
        media_type="text/markdown",
        text="\n".join(lines),
        metadata={"sha256": name},
    )


def test_first_time_ticks_public_non_forks_only() -> None:
    assert starting_ticks(LISTINGS, None) == {"me/pub"}


def test_saved_ticks_are_kept_and_new_public_repos_join() -> None:
    saved = {"login": "me", "ticked": ["me/secret"], "seen": ["me/pub", "me/secret", "me/copy"]}
    listings = [*LISTINGS, _listing("fresh")]

    assert starting_ticks(listings, saved) == {"me/secret", "me/fresh"}


def test_saved_tick_of_a_deleted_repo_or_new_fork_is_dropped() -> None:
    saved = {"login": "me", "ticked": ["me/gone", "me/copy", "me/pub"], "seen": ["me/pub"]}

    assert starting_ticks(LISTINGS, saved) == {"me/pub"}


def test_ticks_round_trip_in_the_store() -> None:
    store = InMemoryStore()
    assert load_ticks(store, "default") is None

    save_ticks(store, "default", "me", {"me/pub"}, {"me/pub", "me/secret"})

    assert load_ticks(store, "default") == {
        "login": "me",
        "ticked": ["me/pub"],
        "seen": ["me/pub", "me/secret"],
    }


def test_forks_are_skipped_with_the_reason() -> None:
    [skipped] = forks(LISTINGS)

    assert (skipped.uri, skipped.reason) == (
        "https://github.com/me/copy",
        "fork; forks are not read",
    )


def test_batches_sort_by_name_ignoring_case_and_hold_at_most_eight() -> None:
    names = ["b", "A", "c", "D", "e", "F", "g", "H", "i", "J"]

    found = batches([_document(n) for n in names])

    assert [[d.name for d in batch] for batch in found] == [
        [f"me/{n}" for n in ["A", "b", "c", "D", "e", "F", "g", "H"]],
        ["me/i", "me/J"],
    ]


def test_combine_joins_texts_with_a_separator_line() -> None:
    one, two = _document("one"), _document("two")

    combined = combine([one, two], "me")

    assert combined.text == one.text + "\n" + "=" * 40 + "\n" + two.text
    assert combined.name == "github: me (one..two)"
    assert combined.connector == "github"
    assert combined.uri == "https://github.com/me"
    assert combined.metadata["repos"] == "me/one,me/two"
    assert len(combined.metadata["sha256"]) == 64


def test_index_has_line_ranges_and_values_but_no_readme_text() -> None:
    one, two = _document("one", readme="Secret README words"), _document("two", readme=None)
    combined = combine([one, two], "me")
    lines = combined.text.splitlines()

    index = index_lines([one, two])

    assert index[0] == (
        "- me/one: lines 1-6; description: A one tool; languages: Python 100%; "
        "commits: 2 on main, first 2025-01-01, last 2025-01-02; README 19 characters"
    )
    assert index[1].startswith("- me/two: lines 8-12;")
    assert index[1].endswith("README none")
    assert lines[7] == "Repository: me/two" and lines[11] == "two README: (none)"
    assert "Secret" not in "\n".join(index)
