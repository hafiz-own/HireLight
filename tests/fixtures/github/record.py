"""Record the GitHub fixtures: 14 of bitbyte's public repos, GET requests only (V-005, D49).

Run from the repo root: `uv run python tests/fixtures/github/record.py`. It uses the
connector's own client (so only GET can leave), refuses a private repo, and keeps only
the fields the connector reads: no emails, permissions, private repo counts or drafts.
"""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx

from hirelight.connectors.github import GitHubConnector
from hirelight.testing import replay_key

HERE = Path(__file__).parent
REPOS = [
    "Dots_and_Boxes",
    "space_invaders",
    "story_scene",
    "Dots_and_boxes_CLI",
    "Coding-Agent",
    "feeder-24",
    "calculator-mcp-server",
    "carouself",
    "Vision-Voice",
    "Youtube-Video-query-solver",
    "Calculator",
    "neetcode-submissions-etgrd7oc",
    "ccna_resources",
    "dotfiles",
]
REPO_FIELDS = (
    "name",
    "full_name",
    "html_url",
    "description",
    "topics",
    "homepage",
    "archived",
    "default_branch",
    "pushed_at",
    "updated_at",
    "private",
    "fork",
)


def trim(path: str, status: int, body: Any) -> Any:
    """Only what the connector reads from each kind of response."""
    if status >= 400:
        return {"message": body.get("message", "")}
    if path.endswith("/commits"):
        return [{"commit": {"committer": {"date": c["commit"]["committer"]["date"]}}} for c in body]
    if path.endswith("/releases"):
        keep = ("name", "tag_name", "draft", "published_at")
        return [{k: r[k] for k in keep} for r in body if not r["draft"]]
    if path.endswith("/readme"):
        return {k: body[k] for k in ("path", "content", "encoding")}
    if path.endswith("/languages"):
        return body
    return {k: body.get(k) for k in REPO_FIELDS}


class Recording(httpx.BaseTransport):
    """Sends through the real transport and keeps each trimmed response."""

    def __init__(self) -> None:
        self.inner = httpx.HTTPTransport()
        self.saved: dict[str, dict[str, Any]] = {}

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self.inner.handle_request(request)
        response.read()
        entry: dict[str, Any] = {
            "status": response.status_code,
            "body": trim(request.url.path, response.status_code, response.json()),
        }
        if "link" in response.headers:  # commit pages only: the count comes from it
            entry["headers"] = {"Link": response.headers["link"]}
        self.saved[replay_key(request.url)] = entry
        return response


def write(name: str, entries: dict[str, Any]) -> None:
    (HERE / f"{name}.json").write_text(json.dumps(entries, indent=1, sort_keys=True) + "\n")


def main() -> None:
    listing = GitHubConnector()
    login = listing.login()
    owned = {repo.name: repo for repo in listing.list_repos()}
    missing = [name for name in REPOS if name not in owned]
    private = [name for name in REPOS if name in owned and owned[name].private]
    if missing or private:
        raise SystemExit(f"refusing: missing {missing}, private {private}")
    write("user", {"/user": {"status": 200, "body": {"login": login}}})
    # No Link header: its last page number would reveal the total repo count.
    repos = [asdict(owned[name]) for name in REPOS]
    write(
        "user_repos", {"/user/repos?affiliation=owner&per_page=100": {"status": 200, "body": repos}}
    )
    for name in REPOS:
        recording = Recording()
        result = GitHubConnector(transport=recording).fetch(f"{login}/{name}")
        write(name, recording.saved)
        print(name, "ok" if result.documents else result.skipped)


if __name__ == "__main__":
    main()
