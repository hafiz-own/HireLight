"""`ingest_github`: which repos are read, batches, GitHub evidence, reruns (V-005, D49).

The 14 saved repos replay through `httpx.MockTransport`; the model is scripted. One `task`
per turn, because the main agent and the repo-reader play from the same script.
"""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from langchain.messages import AIMessage, HumanMessage
from langgraph.store.memory import InMemoryStore

from hirelight.components.vault.api import ingest_github, load_ticks, save_ticks, sources_dir
from hirelight.config import AppSettings
from hirelight.connectors import ConnectorError, github
from hirelight.connectors.github import GitHubConnector
from hirelight.contracts import IngestReport, Profile
from hirelight.storage import load_facts, load_questions, put_fact
from hirelight.testing import tool_call

Replay = Callable[..., tuple[GitHubConnector, httpx.MockTransport]]
OWNER = "hafiz-own"
PROFILE = Path(__file__).parents[3] / "fixtures" / "contracts" / "profile.json"
ALL = [
    "Calculator",
    "calculator-mcp-server",
    "carouself",
    "ccna_resources",
    "Coding-Agent",
    "dotfiles",
    "Dots_and_Boxes",
    "Dots_and_boxes_CLI",
    "feeder-24",
    "neetcode-submissions-etgrd7oc",
    "space_invaders",
    "story_scene",
    "Vision-Voice",
    "Youtube-Video-query-solver",
]
CODING_AGENT_LINE = "A coding agent in the VS Code sidebar"
DONE = AIMessage(content="Done.")


def _full(*names: str) -> set[str]:
    return {f"{OWNER}/{name}" for name in names}


@pytest.fixture
def run_github(
    tmp_path: Path, store: InMemoryStore, github_replay: Replay, scripted: Callable
) -> Callable[..., tuple[IngestReport, object]]:
    """Return `run(*replies, repos=None, force=False, overrides=None)`: one ingest over the
    replayed repos (plus hand-made responses)."""

    def run(
        *replies: object,
        repos: list[str] | None = None,
        force: bool = False,
        overrides: dict | None = None,
    ):
        connector, _ = github_replay(overrides)
        model, script = scripted(*replies)
        report = ingest_github(
            repos,
            force=force,
            store=store,
            data_dir=tmp_path,
            model=model,
            settings=AppSettings(),
            connector=connector,
        )
        return report, script

    return run


# --- which repos ---


def test_first_time_reads_public_non_forks_in_two_sorted_batches(
    run_github: Callable, tmp_path: Path
) -> None:
    report, script = run_github(DONE, DONE)

    assert [d.name for d in report.documents] == [
        f"github: {OWNER} (Calculator..feeder-24)",
        f"github: {OWNER} (neetcode-submissions-etgrd7oc..Youtube-Video-query-solver)",
    ]
    assert all(d.document_type == "github" and d.status == "complete" for d in report.documents)
    assert [(s.uri, s.reason) for s in report.skipped_files] == [
        (f"https://github.com/{OWNER}/dotfiles", "fork; forks are not read")
    ]
    files = sorted(sources_dir(tmp_path).glob("*.txt"))
    assert {f.stem for f in files} == {d.document_id for d in report.documents}
    first = (sources_dir(tmp_path) / f"{report.documents[0].document_id}.txt").read_text()
    assert first.count("Repository: ") == 8
    assert script.calls == 2


def test_saved_ticks_are_used_and_a_new_repo_follows_the_first_time_rule(
    run_github: Callable, store: InMemoryStore
) -> None:
    seen = _full(*ALL) - _full("carouself")  # carouself is new since the save
    save_ticks(store, "default", OWNER, _full("Calculator"), seen)

    report, _ = run_github(DONE)

    assert report.documents[0].name == f"github: {OWNER} (Calculator..carouself)"


def test_given_repos_are_read_once_and_nothing_is_saved(
    run_github: Callable, store: InMemoryStore
) -> None:
    report, _ = run_github(DONE, repos=["Calculator", f"{OWNER}/carouself", "dotfiles"])

    assert report.documents[0].name == f"github: {OWNER} (Calculator..carouself)"
    assert any(s.reason.startswith("fork") for s in report.skipped_files)
    assert load_ticks(store, "default") is None


def test_unknown_repo_is_skipped(run_github: Callable) -> None:
    report, _ = run_github(DONE, repos=["Calculator", "no-such-repo"])

    assert (f"https://github.com/{OWNER}/no-such-repo", "not found or no access") in {
        (s.uri, s.reason) for s in report.skipped_files
    }


# --- the run ---


def test_scripted_task_report_and_proposal_store_github_evidence(
    run_github: Callable, store: InMemoryStore
) -> None:
    report_json = {
        "repo": f"{OWNER}/Coding-Agent",
        "keep": True,
        "summary": {"text": "A coding agent in the VS Code sidebar", "quote": CODING_AGENT_LINE},
    }
    entry = {"kind": "project", "text": "Coding Agent", "quote": CODING_AGENT_LINE}
    task = {"description": f"Read {OWNER}/Coding-Agent", "subagent_type": "repo-reader"}
    report, _ = run_github(
        tool_call("task", task, "t1"),
        tool_call("RepoReport", report_json, "r1"),
        tool_call("propose_entry", entry, "p1"),
        tool_call("propose_fact", {"kind": "skill", "text": "Rust", "quote": "Rust"}, "p2"),
        DONE,
        repos=["Coding-Agent", "Calculator"],
    )

    [fact] = load_facts(store)
    [evidence] = fact.evidence
    assert (fact.text, fact.status) == ("Coding Agent", "proposed")
    assert evidence.source_type == "github"
    assert evidence.source_ref == f"https://github.com/{OWNER}/Coding-Agent"
    assert evidence.location.startswith(f"{OWNER}/Coding-Agent, line ")
    [result] = report.documents
    assert result.facts_proposed == [fact.id]
    assert result.model_calls == 5  # the repo-reader's call is counted in the batch


def _clone(base: str) -> dict[str, dict]:
    """Hand-made `aaa/clone`: sorts before Coding-Agent, with the very same languages."""
    meta = {
        "name": "clone",
        "full_name": "aaa/clone",
        "html_url": "https://github.com/aaa/clone",
        "default_branch": "main",
    }
    commit = {"commit": {"committer": {"date": "2025-01-01T00:00:00Z"}}}
    languages = {"Python": 63, "JavaScript": 29, "CSS": 7, "HTML": 1}
    return {
        base: {"status": 200, "body": meta},
        f"{base}/languages": {"status": 200, "body": languages},
        f"{base}/readme": {"status": 404, "body": {"message": "Not Found"}},
        f"{base}/commits?per_page=1": {"status": 200, "body": [commit]},
        f"{base}/releases?per_page=5": {"status": 200, "body": []},
    }


def test_code_line_quote_names_its_own_repo_despite_same_languages(
    run_github: Callable, store: InMemoryStore, tmp_path: Path
) -> None:
    languages = "languages: Python 63%, JavaScript 29%, CSS 7%, HTML 1%"
    quote = f"Coding-Agent {languages}"
    report, _ = run_github(
        tool_call("propose_fact", {"kind": "project", "text": "Coding Agent", "quote": quote}),
        DONE,
        repos=["aaa/clone", "Coding-Agent"],
        overrides=_clone("/repos/aaa/clone"),
    )

    text = (sources_dir(tmp_path) / f"{report.documents[0].document_id}.txt").read_text()
    assert text.index(f"clone {languages}") < text.index(quote)  # the clone comes first
    [fact] = load_facts(store)
    assert fact.evidence[0].location.startswith(f"{OWNER}/Coding-Agent, line ")


def test_stored_cv_project_gains_evidence_and_no_question(
    run_github: Callable, store: InMemoryStore
) -> None:
    for fact in Profile.model_validate_json(PROFILE.read_text()).facts:
        put_fact(store, fact.model_copy(update={"status": "proposed"}))
    entry = {
        "kind": "project",
        "text": "Dots and Boxes",
        "quote": "Dots_and_Boxes languages: Python 100%",
        "existing_fact_id": "fact_proj03",
    }

    report, _ = run_github(tool_call("propose_entry", entry), DONE, repos=["Dots_and_Boxes"])

    stored = next(f for f in load_facts(store) if f.id == "fact_proj03")
    assert stored.evidence[-1].source_type == "github"
    assert report.documents[0].facts_unchanged == ["fact_proj03"]
    assert load_questions(store) == []


# --- reruns ---


def test_unchanged_repo_is_skipped_and_force_reads_it(
    run_github: Callable, store: InMemoryStore
) -> None:
    run_github(DONE, repos=["Calculator"])
    [record] = store.search(("default", "sources"))

    again, script = run_github(repos=["Calculator"])
    forced, _ = run_github(DONE, repos=["Calculator"], force=True)

    assert again.documents == []
    assert any(s.reason.startswith("unchanged since") for s in again.skipped_files)
    assert script.calls == 0
    assert forced.documents[0].status == "complete"
    assert record.value["content_sha256"]  # the commits-free hash (V-006, D50)


def test_failed_batch_is_incomplete_and_read_again(run_github: Callable) -> None:
    failed, _ = run_github(RuntimeError("model down"), repos=["Calculator"])
    again, _ = run_github(DONE, repos=["Calculator"])

    assert (failed.documents[0].status, failed.documents[0].reason) == ("incomplete", "model down")
    assert again.documents[0].status == "complete"


def test_nothing_to_read_makes_no_model_call(run_github: Callable) -> None:
    report, script = run_github(repos=["dotfiles"])

    assert report.documents == []
    assert report.finished_at is not None
    assert script.calls == 0


def test_no_token_makes_no_model_call(
    tmp_path: Path, store: InMemoryStore, scripted: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(github, "resolve_token", lambda: None)
    model, script = scripted(DONE)

    with pytest.raises(ConnectorError, match="No GitHub token"):
        ingest_github(
            store=store,
            data_dir=tmp_path,
            model=model,
            settings=AppSettings(),
            connector=GitHubConnector(transport=httpx.MockTransport(lambda r: httpx.Response(500))),
        )

    assert script.calls == 0


def test_first_message_holds_the_index(
    tmp_path: Path, store: InMemoryStore, github_replay: Replay, recording_model: Callable
) -> None:
    connector, _ = github_replay()
    model = recording_model()

    ingest_github(
        ["Calculator", "carouself"],
        store=store,
        data_dir=tmp_path,
        model=model,
        settings=AppSettings(),
        connector=connector,
    )

    [first] = [m for m in model.prompts[0] if isinstance(m, HumanMessage)]
    assert f"- {OWNER}/Calculator: lines 1-" in first.content
    assert f"- {OWNER}/carouself: lines " in first.content
    assert "Custom Calculator" not in first.content
