"""`sync`: new or changed repos, changed files read before, the cap (V-006, D50).

The 14 saved repos replay through `httpx.MockTransport`; the model is scripted. The
`synced` fixture plays an earlier V-005 ingest of 12 repos (all but `Coding-Agent` and the
fork), saves their ticks, and stores bitbyte's CV facts, half of them confirmed.
"""

import base64
from collections.abc import Callable
from pathlib import Path

import pytest
from langchain.messages import AIMessage
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.api import (
    CAP_REASON,
    GITHUB_TIP,
    GONE_REASON,
    ingest,
    ingest_github,
    save_ticks,
    sync,
)
from hirelight.config import AppSettings
from hirelight.contracts import IngestReport, Profile
from hirelight.storage import load_facts, load_questions, put_fact
from hirelight.testing import github_change, tool_call

OWNER = "hafiz-own"
GITHUB_FIXTURES = Path(__file__).parents[2] / "fixtures" / "github"
PROFILE = Path(__file__).parents[3] / "fixtures" / "contracts" / "profile.json"
READ_BEFORE = [
    "Calculator",
    "calculator-mcp-server",
    "carouself",
    "ccna_resources",
    "Dots_and_Boxes",
    "Dots_and_boxes_CLI",
    "feeder-24",
    "neetcode-submissions-etgrd7oc",
    "space_invaders",
    "story_scene",
    "Vision-Voice",
    "Youtube-Video-query-solver",
]
EVERY_REPO = {f"{OWNER}/{name}" for name in [*READ_BEFORE, "Coding-Agent", "dotfiles"]}
DONE = AIMessage(content="Done.")


def _one_commit(name: str, date: str = "2026-12-06T09:00:00Z") -> dict[str, dict]:
    """A push that only changes the commits line: one commit, a new date."""
    body = [{"commit": {"committer": {"date": date}}}]
    return {
        **github_change(GITHUB_FIXTURES, f"{OWNER}/{name}", pushed_at=date),
        f"/repos/{OWNER}/{name}/commits?per_page=1": {"status": 200, "body": body},
    }


def _readme(name: str, text: str) -> dict[str, dict]:
    """A push that changes the README."""
    content = base64.b64encode(text.encode()).decode()
    body = {"path": "README.md", "content": content}
    pushed = github_change(GITHUB_FIXTURES, f"{OWNER}/{name}", pushed_at="2026-12-06T10:00:00Z")
    return {**pushed, f"/repos/{OWNER}/{name}/readme": {"status": 200, "body": body}}


def _done(tokens: int) -> AIMessage:
    """A final reply that reports `tokens` input tokens, to drive the cap."""
    usage = {"input_tokens": tokens, "output_tokens": 0, "total_tokens": tokens}
    # The usage callback keys counts by model name; without one it drops them.
    return AIMessage(
        content="Done.", usage_metadata=usage, response_metadata={"model_name": "fake"}
    )


@pytest.fixture
def note(tmp_path: Path) -> Path:
    """A note outside the data folder; tests ingest, edit or delete it."""
    path = tmp_path / "notes" / "fyp.md"
    path.parent.mkdir()
    path.write_text("# FYP\n\nI built a job-hunting agent called HireLight.\n")
    return path


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def run_sync(
    data_dir: Path, store: InMemoryStore, github_replay: Callable, scripted: Callable
) -> Callable[..., tuple[IngestReport, object, list]]:
    """Return `run(*replies, source=None, overrides=None, max_tokens=None)`: one sync."""

    def run(
        *replies: object,
        source: str | None = None,
        overrides: dict | None = None,
        max_tokens: int | None = None,
    ):
        connector, transport = github_replay(overrides)
        model, script = scripted(*replies)
        report = sync(
            source,
            max_tokens=max_tokens,
            store=store,
            data_dir=data_dir,
            model=model,
            settings=AppSettings(),
            connector=connector,
        )
        return report, script, transport.requests

    return run


@pytest.fixture
def ingest_note(data_dir: Path, store: InMemoryStore, scripted: Callable) -> Callable[..., None]:
    """Return `run(path, force=False)`: an earlier `vault ingest` of a file, scripted."""

    def run(path: Path, force: bool = False) -> None:
        model, _ = scripted(DONE)
        ingest(
            path, force=force, store=store, data_dir=data_dir, model=model, settings=AppSettings()
        )

    return run


@pytest.fixture
def synced(
    data_dir: Path, store: InMemoryStore, github_replay: Callable, scripted: Callable
) -> list[str]:
    """Play the earlier ingest of the 12 repos and store the CV facts; return their ids."""
    connector, _ = github_replay()
    model, _ = scripted(DONE, DONE)  # 12 repos: batches of 8 and 4
    ingest_github(
        READ_BEFORE,
        store=store,
        data_dir=data_dir,
        model=model,
        settings=AppSettings(),
        connector=connector,
    )
    ticked = {f"{OWNER}/{name}" for name in READ_BEFORE}
    save_ticks(store, "default", OWNER, ticked, EVERY_REPO)
    facts = Profile.model_validate_json(PROFILE.read_text()).facts
    for number, fact in enumerate(facts):
        put_fact(
            store, fact.model_copy(update={"status": "confirmed" if number % 2 else "proposed"})
        )
    return [fact.id for fact in facts]


# --- GitHub ---


def test_new_repo_gives_one_proposed_entry_and_no_change_to_stored_facts(
    run_sync: Callable, store: InMemoryStore, synced: list[str]
) -> None:
    """The PRD acceptance: a new repo produces one proposal and no confirmed change."""
    ticked = {f"{OWNER}/{name}" for name in READ_BEFORE}
    save_ticks(store, "default", OWNER, ticked, EVERY_REPO - {f"{OWNER}/Coding-Agent"})
    before = {f.id: (f.status, f.text, f.details) for f in load_facts(store)}
    summary = "A coding agent in the VS Code sidebar"
    bullet = "It reads and searches your project, edits files, runs commands and searches the web"
    languages = "Coding-Agent languages: Python 63%, JavaScript 29%, CSS 7%, HTML 1%"
    repo_report = {
        "repo": f"{OWNER}/Coding-Agent",
        "keep": True,
        "summary": {"text": summary, "quote": summary},
        "bullets": [{"text": bullet, "quote": bullet}],
    }
    entry = {
        "kind": "project",
        "text": "Coding Agent",
        "quote": summary,
        "bullets": [{"text": bullet, "quote": bullet}],
    }
    skills = {
        "category": "Languages",
        "quote": languages,
        "items": [{"text": "Python"}, {"text": "JavaScript"}],
    }
    task = {"description": f"Read {OWNER}/Coding-Agent", "subagent_type": "repo-reader"}

    report, _, _ = run_sync(
        tool_call("task", task, "t1"),
        tool_call("RepoReport", repo_report, "r1"),
        tool_call("propose_entry", entry, "p1"),
        tool_call("propose_skills", skills, "p2"),
        DONE,
        source="github",
    )

    [result] = report.documents
    assert result.name.startswith("github:") and result.status == "complete"
    after = {f.id: f for f in load_facts(store)}
    new = [f for fid, f in after.items() if fid not in before]
    entries = [f for f in new if f.kind == "project" and f.part_of is None]
    assert [f.text for f in entries] == ["Coding Agent"]
    assert {f.status for f in new} == {"proposed"}
    assert len(new) == 2  # the entry and its bullet
    # Python and JavaScript are stored from the CV: the repo adds evidence (D45), no copy.
    assert after["fact_skill_python"].evidence[-1].source_type == "github"
    assert all(
        (f.status, f.text, f.details) == before[fid] for fid, f in after.items() if fid in before
    )
    assert load_questions(store) == []


def test_commit_only_change_makes_no_model_call(run_sync: Callable, synced: list[str]) -> None:
    report, script, _ = run_sync(source="github", overrides=_one_commit("Calculator"))

    assert report.documents == []
    assert script.calls == 0
    assert any(
        s.uri.endswith("/Calculator") and s.reason.startswith("unchanged since")
        for s in report.skipped_files
    )


def test_readme_change_reads_the_repo_again(run_sync: Callable, synced: list[str]) -> None:
    report, script, _ = run_sync(DONE, source="github", overrides=_readme("Calculator", "# v2"))

    assert [d.name for d in report.documents] == [f"github: {OWNER} (Calculator..Calculator)"]
    assert script.calls == 1


def test_v005_record_without_content_hash_is_read_once(
    run_sync: Callable, store: InMemoryStore, synced: list[str]
) -> None:
    for item in store.search(("default", "sources"), limit=100):
        value = {k: v for k, v in item.value.items() if k != "content_sha256"}
        store.put(item.namespace, item.key, value)

    first, _, _ = run_sync(DONE, source="github", overrides=_one_commit("Calculator"))
    later = _one_commit("Calculator", "2026-12-07T09:00:00Z")
    second, script, _ = run_sync(source="github", overrides=later)

    assert len(first.documents) == 1  # the full hash differs: read once
    assert second.documents == [] and script.calls == 0


def test_no_saved_ticks_skips_github_with_the_tip_and_files_still_run(
    run_sync: Callable, ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    note.write_text(note.read_text() + "It ranks jobs.\n")

    report, _, requests = run_sync(DONE)

    assert {"uri": "github", "reason": GITHUB_TIP} in [s.model_dump() for s in report.skipped_files]
    assert requests == []
    assert [d.name for d in report.documents] == ["fyp.md"]


def test_github_error_is_one_skipped_item_and_files_still_run(
    run_sync: Callable, synced: list[str], ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    note.write_text(note.read_text() + "It ranks jobs.\n")

    report, _, _ = run_sync(DONE, overrides={"/user": {"status": 401, "body": {"message": "Bad"}}})

    [github] = [s for s in report.skipped_files if s.uri == "github"]
    assert "401" in github.reason
    assert [d.name for d in report.documents] == ["fyp.md"]


# --- files ---


def test_changed_file_is_ingested_again(
    run_sync: Callable, ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    note.write_text(note.read_text() + "It ranks jobs.\n")

    report, script, _ = run_sync(DONE, source="files")

    assert [(d.name, d.status) for d in report.documents] == [("fyp.md", "complete")]
    assert script.calls == 1


def test_unchanged_file_makes_no_model_call(
    run_sync: Callable, ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)

    report, script, _ = run_sync(source="files")

    assert report.documents == []
    assert script.calls == 0
    assert [s.reason[:15] for s in report.skipped_files] == ["unchanged since"]


def test_gone_file_is_reported_and_its_facts_unchanged(
    run_sync: Callable, store: InMemoryStore, synced: list[str], ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    before = [f.model_dump() for f in load_facts(store)]
    note.unlink()

    report, script, _ = run_sync(source="files")

    assert [s.model_dump() for s in report.skipped_files] == [
        {"uri": str(note.resolve()), "reason": GONE_REASON}
    ]
    assert script.calls == 0
    assert [f.model_dump() for f in load_facts(store)] == before


def test_a_path_recorded_twice_is_read_once(
    run_sync: Callable, ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    ingest_note(note, force=True)
    note.write_text(note.read_text() + "It ranks jobs.\n")

    report, script, _ = run_sync(DONE, source="files")

    assert len(report.documents) == 1 and script.calls == 1


# --- the cap and the source ---


def test_cap_stops_new_work_and_the_rest_is_read_next_time(
    run_sync: Callable, synced: list[str], ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    note.write_text(note.read_text() + "It ranks jobs.\n")
    changed = _readme("Calculator", "# v2")

    capped, _, _ = run_sync(_done(600), overrides=changed, max_tokens=500)
    later, _, _ = run_sync(DONE, overrides=changed, max_tokens=500)

    assert [d.name.split(" (")[0] for d in capped.documents] == [f"github: {OWNER}"]
    assert {"uri": str(note.resolve()), "reason": CAP_REASON} in [
        s.model_dump() for s in capped.skipped_files
    ]
    assert [d.name for d in later.documents] == ["fyp.md"]  # the repo is recorded now


def test_source_github_reads_no_files(
    run_sync: Callable, synced: list[str], ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)
    note.write_text(note.read_text() + "It ranks jobs.\n")

    report, script, requests = run_sync(source="github")

    assert report.target == "sync:github"
    assert report.documents == [] and script.calls == 0
    assert requests


def test_source_files_makes_no_github_call(
    run_sync: Callable, synced: list[str], ingest_note: Callable, note: Path
) -> None:
    ingest_note(note)

    report, _, requests = run_sync(source="files")

    assert report.target == "sync:files"
    assert requests == []


def test_sync_github_over_unchanged_repos_skips_them_from_the_listing(
    run_sync: Callable, synced: list[str]
) -> None:
    report, script, requests = run_sync(source="github")

    reasons = {s.uri.rsplit("/", 1)[-1]: s.reason for s in report.skipped_files}
    assert report.documents == [] and script.calls == 0
    assert all(reasons[name].endswith("(listing)") for name in READ_BEFORE)
    assert not any(url.endswith("/languages") for _, url in requests)
