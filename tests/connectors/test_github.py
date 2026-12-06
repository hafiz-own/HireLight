"""The GitHub connector: GET only, token order, the code-built repo text (V-005, D49).

Saved responses of 14 public repos replay through `httpx.MockTransport`; edge cases are
hand-made responses inside the tests. No test reaches the network or runs the real `gh`.
"""

import base64
import logging
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from hirelight.connectors import ConnectorError, discover_connectors, github
from hirelight.connectors.github import (
    NO_TOKEN,
    README_LIMIT,
    Commits,
    GitHubConnector,
    releases_line,
    repo_text,
    resolve_token,
)

Replay = Callable[..., tuple[GitHubConnector, httpx.MockTransport]]
EXPECTED = Path(__file__).parents[1] / "fixtures" / "github" / "expected"
OWNER = "hafiz-own"
READ = [
    "Calculator",
    "calculator-mcp-server",
    "carouself",
    "ccna_resources",
    "Coding-Agent",
    "Dots_and_Boxes",
    "Dots_and_boxes_CLI",
    "feeder-24",
    "neetcode-submissions-etgrd7oc",
    "space_invaders",
    "story_scene",
    "Vision-Voice",
    "Youtube-Video-query-solver",
]
META = {
    "name": "demo",
    "full_name": "me/demo",
    "html_url": "https://github.com/me/demo",
    "description": None,
    "topics": [],
    "homepage": "",
    "archived": False,
    "default_branch": "main",
}


def _readme(text: str) -> dict[str, str]:
    content = base64.b64encode(text.encode()).decode()
    return {"path": "README.md", "content": content, "encoding": "base64"}


def _commit(date: str) -> dict:
    return {"commit": {"committer": {"date": f"{date}T10:00:00Z"}}}


def _repo(name: str, **meta: object) -> dict[str, dict]:
    """Hand-made responses for one small repo `me/<name>`: one commit, no Link header."""
    base = f"/repos/me/{name}"
    url = f"https://github.com/me/{name}"
    body = META | {"name": name, "full_name": f"me/{name}", "html_url": url} | meta
    return {
        base: {"status": 200, "body": body},
        f"{base}/languages": {"status": 200, "body": {"Python": 990, "Shell": 10}},
        f"{base}/readme": {"status": 200, "body": _readme(f"# {name}\nA small tool.")},
        f"{base}/commits?per_page=1": {"status": 200, "body": [_commit("2025-01-02")]},
        f"{base}/releases?per_page=5": {"status": 200, "body": []},
    }


# --- the code-built text (pure) ---


def test_repo_text_lines_start_with_the_repo_name() -> None:
    text = repo_text(
        META,
        {"Python": 900, "HTML": 95, "CSS": 5},
        ("README.md", "# demo\nHello"),
        Commits(3, "2025-01-01", "2025-02-01"),
        [{"name": "v1", "tag_name": "v1", "published_at": "2025-02-01T00:00:00Z"}],
    )

    lines = text.splitlines()
    assert lines[0] == "Repository: me/demo"
    code_lines = lines[1 : lines.index("demo README (README.md):") + 1]
    assert all(line.startswith("demo ") for line in code_lines)
    assert "demo languages: Python 90%, HTML 10%" in lines  # CSS is under 1%
    assert "demo commits: 3 on main, first 2025-01-01, last 2025-02-01" in lines
    assert "demo releases: v1 (2025-02-01)" in lines
    assert "demo description: (none)" in lines
    assert text.endswith("# demo\nHello")


def test_repo_text_without_readme_languages_or_releases() -> None:
    text = repo_text(META, {}, None, Commits(1, "2025-01-01", "2025-01-01"), [])

    assert "demo README: (none)" in text
    assert "demo languages: (none)" in text
    assert "demo releases: (none)" in text


def test_long_readme_is_cut_with_a_marker() -> None:
    long = "x" * (README_LIMIT + 50)

    text = repo_text(META, {}, ("README.md", long), Commits(1, "2025-01-01", "2025-01-01"), [])

    assert "x" * README_LIMIT + "\n[README cut at 8,000 characters]" in text
    assert "x" * (README_LIMIT + 1) not in text


# --- token ---


def test_dotenv_token_wins_over_gh(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (isolated / ".env").write_text("GITHUB_TOKEN=env-token\n")
    monkeypatch.setattr(github, "_gh_token", lambda: "gh-token")

    assert resolve_token() == ("env-token", "env")


def test_gh_token_used_without_dotenv(isolated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "_gh_token", lambda: "gh-token")

    assert resolve_token() == ("gh-token", "gh")


def test_no_token_raises_before_any_request(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(github, "_gh_token", lambda: None)
    sent: list[httpx.Request] = []
    connector = GitHubConnector(transport=httpx.MockTransport(sent.append))

    with pytest.raises(ConnectorError) as error:
        connector.login()

    assert str(error.value) == NO_TOKEN
    assert sent == []


def test_building_the_connector_runs_no_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> None:
        raise AssertionError("gh was run")

    monkeypatch.setattr(github, "_gh_token", fail)

    GitHubConnector()


def test_token_never_logged(
    github_replay: Replay, caplog: pytest.LogCaptureFixture, github_token: str
) -> None:
    connector, _ = github_replay()

    with caplog.at_level(logging.DEBUG):
        connector.fetch(f"{OWNER}/Dots_and_Boxes")

    assert caplog.records
    assert github_token not in caplog.text


# --- GET only ---


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_writes_raise_before_the_transport(github_replay: Replay, method: str) -> None:
    connector, transport = github_replay()

    with pytest.raises(ConnectorError, match="GET requests only"):
        getattr(connector._client(), method)(f"/repos/{OWNER}/Dots_and_Boxes")

    assert transport.requests == []


def test_listing_and_fetching_all_repos_sends_only_gets(github_replay: Replay) -> None:
    connector, transport = github_replay()

    listings = connector.list_repos()
    result = connector.fetch(",".join(r.full_name for r in listings))

    assert len(listings) == 14
    assert {method for method, _ in transport.requests} == {"GET"}
    assert len(result.documents) == 14


# --- errors ---


def test_401_raises(github_replay: Replay) -> None:
    connector, _ = github_replay({"/user": {"status": 401, "body": {"message": "Bad"}}})

    with pytest.raises(ConnectorError, match=r"refused the token \(401\)"):
        connector.login()


def test_rate_limit_names_the_reset_time(github_replay: Replay) -> None:
    limited = {
        "status": 403,
        "headers": {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1767225600"},
        "body": {"message": "API rate limit exceeded"},
    }
    connector, _ = github_replay({f"/repos/{OWNER}/Calculator": limited})

    with pytest.raises(ConnectorError, match="resets at 00:00 UTC"):
        connector.fetch(f"{OWNER}/Calculator")


def test_one_bad_repo_is_skipped_and_the_others_return(github_replay: Replay) -> None:
    connector, _ = github_replay(
        {
            **_repo("empty"),
            "/repos/me/empty/commits?per_page=1": {"status": 409, "body": {"message": "empty"}},
        }
    )

    result = connector.fetch(f"me/empty, me/gone, {OWNER}/Calculator")

    assert [d.name for d in result.documents] == [f"{OWNER}/Calculator"]
    assert {(s.uri, s.reason) for s in result.skipped} == {
        ("https://github.com/me/empty", "empty repository (no commits)"),
        ("https://github.com/me/gone", "not found or no access"),
    }


def test_network_error_skips_only_that_repo(github_replay: Replay) -> None:
    connector, transport = github_replay()
    handler = transport.handler

    def flaky(request: httpx.Request) -> httpx.Response:
        if "Calculator" in request.url.path:
            raise httpx.ConnectError("down", request=request)
        return handler(request)

    transport.handler = flaky

    result = connector.fetch(f"{OWNER}/Calculator,{OWNER}/carouself")

    assert [d.name for d in result.documents] == [f"{OWNER}/carouself"]
    assert result.skipped[0].reason.startswith("network error")


# --- one repo, one document ---


def test_dots_and_boxes_text_equals_the_saved_text(github_replay: Replay) -> None:
    connector, _ = github_replay()

    [document] = connector.fetch(f"{OWNER}/Dots_and_Boxes").documents

    assert document.text == (EXPECTED / "Dots_and_Boxes.txt").read_text()
    assert "Dots_and_Boxes commits: 13 on master" in document.text
    assert document.connector == "github"
    assert document.uri == f"https://github.com/{OWNER}/Dots_and_Boxes"
    assert document.media_type == "text/markdown"
    assert set(document.metadata) == {
        "sha256",
        "content_sha256",
        "repo",
        "default_branch",
        "pushed_at",
        "updated_at",
        "releases",
        "private",
    }
    assert document.metadata["private"] == "false"


ONE_NEW_COMMIT = {
    f"/repos/{OWNER}/Coding-Agent/commits?per_page=1": {
        "status": 200,
        "body": [{"commit": {"committer": {"date": "2026-12-06T09:00:00Z"}}}],
    }
}
NEW_README = {
    f"/repos/{OWNER}/Coding-Agent/readme": {
        "status": 200,
        "body": {"path": "README.md", "content": base64.b64encode(b"# Coding Agent v2").decode()},
    }
}


def _coding_agent(github_replay: Replay, overrides: dict | None = None) -> dict[str, str]:
    connector, _ = github_replay(overrides)
    return connector.fetch(f"{OWNER}/Coding-Agent").documents[0].metadata


def test_commit_only_change_keeps_the_content_hash(github_replay: Replay) -> None:
    before, after = _coding_agent(github_replay), _coding_agent(github_replay, ONE_NEW_COMMIT)

    assert after["sha256"] != before["sha256"]
    assert after["content_sha256"] == before["content_sha256"]


def test_readme_change_changes_the_content_hash(github_replay: Replay) -> None:
    before, after = _coding_agent(github_replay), _coding_agent(github_replay, NEW_README)

    assert after["content_sha256"] != before["content_sha256"]


def test_every_code_line_of_every_repo_starts_with_its_name(github_replay: Replay) -> None:
    connector, _ = github_replay()

    for document in connector.fetch(",".join(f"{OWNER}/{n}" for n in READ)).documents:
        lines = document.text.splitlines()
        name = document.name.split("/")[1]
        end = next(i for i, line in enumerate(lines) if line.startswith(f"{name} README"))
        assert all(line.startswith(f"{name} ") for line in lines[1 : end + 1]), name


def test_one_commit_without_link_header(github_replay: Replay) -> None:
    connector, _ = github_replay(_repo("tiny"))

    [document] = connector.fetch("me/tiny").documents

    assert "tiny commits: 1 on main, first 2025-01-02, last 2025-01-02" in document.text
    assert "tiny languages: Python 99%, Shell 1%" in document.text


def test_missing_readme_and_draft_release(github_replay: Replay) -> None:
    draft = {"name": "secret plan", "tag_name": "", "draft": True, "published_at": None}
    connector, _ = github_replay(
        {
            **_repo("bare"),
            "/repos/me/bare/readme": {"status": 404, "body": {"message": "Not Found"}},
            "/repos/me/bare/releases?per_page=5": {"status": 200, "body": [draft]},
        }
    )

    [document] = connector.fetch("me/bare").documents

    assert "bare README: (none)" in document.text
    assert "bare releases: (none)" in document.text
    assert "secret plan" not in document.text


def test_list_repos_follows_the_next_link(github_replay: Replay) -> None:
    listing = {
        "name": "a",
        "full_name": "me/a",
        "private": False,
        "fork": False,
        "archived": False,
        "language": None,
        "pushed_at": "2025-01-01T00:00:00Z",
    }
    page2 = "https://api.github.com/user/repos?affiliation=owner&per_page=100&page=2"
    connector, _ = github_replay(
        {
            "/user/repos?affiliation=owner&per_page=100": {
                "status": 200,
                "headers": {"Link": f'<{page2}>; rel="next"'},
                "body": [listing],
            },
            "/user/repos?affiliation=owner&page=2&per_page=100": {
                "status": 200,
                "body": [listing | {"name": "b", "full_name": "me/b"}],
            },
        }
    )

    assert [r.name for r in connector.list_repos()] == ["a", "b"]


def test_registry_discovers_github() -> None:
    assert "github" in {c.name for c in discover_connectors()}


# --- the listing skip's values (V-010, D55) ---

RELEASE = {"name": "v1", "tag_name": "v1", "draft": False, "published_at": "2026-11-04T14:42:11Z"}
DRAFT = {"name": "secret plan", "tag_name": "", "draft": True, "published_at": None}
UNPUBLISHED = {"name": "", "tag_name": "v0", "draft": False, "published_at": None}
LIMITED = {
    "status": 403,
    "headers": {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1767225600"},
    "body": {"message": "API rate limit exceeded"},
}


def test_listing_carries_updated_at_and_default_branch(github_replay: Replay) -> None:
    connector, _ = github_replay()

    listing = {r.name: r for r in connector.list_repos()}["Dots_and_Boxes"]

    assert listing.updated_at == "2025-10-14T09:40:52Z"
    assert listing.default_branch == "master"


def test_document_metadata_carries_updated_at_branch_and_releases_line(
    github_replay: Replay,
) -> None:
    connector, _ = github_replay()

    [document] = connector.fetch(f"{OWNER}/Dots_and_Boxes").documents

    assert document.metadata["updated_at"] == "2025-10-14T09:40:52Z"
    assert document.metadata["default_branch"] == "master"
    line = f"Dots_and_Boxes releases: {document.metadata['releases']}"
    assert line in document.text.splitlines()


def test_releases_line_drops_drafts_and_unpublished_and_says_none() -> None:
    unnamed = RELEASE | {"name": None, "tag_name": "v2"}

    assert (
        releases_line([RELEASE, DRAFT, UNPUBLISHED, unnamed]) == "v1 (2026-11-04), v2 (2026-11-04)"
    )
    assert releases_line([DRAFT, UNPUBLISHED]) == "(none)"
    assert releases_line([]) == "(none)"


def test_releases_of_sends_one_get_and_matches_the_document_line(github_replay: Replay) -> None:
    connector, transport = github_replay()

    line = connector.releases_of(f"{OWNER}/Dots_and_Boxes")

    assert transport.requests == [
        ("GET", f"https://api.github.com/repos/{OWNER}/Dots_and_Boxes/releases?per_page=5")
    ]
    [document] = connector.fetch(f"{OWNER}/Dots_and_Boxes").documents
    assert line == document.metadata["releases"]


@pytest.mark.parametrize("status", [404, 500])
def test_releases_of_is_none_when_github_answers_an_error(
    github_replay: Replay, status: int
) -> None:
    key = "/repos/me/bare/releases?per_page=5"
    connector, _ = github_replay({key: {"status": status, "body": {"message": "no"}}})

    assert connector.releases_of("me/bare") is None


def test_releases_of_is_none_on_a_network_error(github_replay: Replay) -> None:
    connector, transport = github_replay()

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    transport.handler = down

    assert connector.releases_of(f"{OWNER}/Calculator") is None


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        ({"status": 401, "body": {"message": "Bad"}}, r"refused the token \(401\)"),
        (LIMITED, "resets at 00:00 UTC"),
    ],
)
def test_releases_of_raises_on_401_and_spent_rate_limit(
    github_replay: Replay, answer: dict, message: str
) -> None:
    connector, _ = github_replay({f"/repos/{OWNER}/Calculator/releases?per_page=5": answer})

    with pytest.raises(ConnectorError, match=message):
        connector.releases_of(f"{OWNER}/Calculator")
