"""The GitHub connector: reads the user's own repos over the REST API, GET requests only (D49).

No model is called here. Code turns each repo into one text whose every code-written line
starts with the repo name, so a quote from it points at one repo only. The token comes from
`GITHUB_TOKEN` in `.env`, else from `gh auth token`; it is never stored, logged or printed.
"""

import base64
import hashlib
import logging
import subprocess
from dataclasses import dataclass, fields
from datetime import UTC, datetime
from typing import Any, Literal, NamedTuple, Self

import httpx

from hirelight.config import GitHubSettings
from hirelight.connectors.base import Connector, ConnectorError, FetchResult, SkippedItem
from hirelight.contracts import SourceDocument

logger = logging.getLogger(__name__)

API = "https://api.github.com"
README_LIMIT = 8_000
NO_TOKEN = "No GitHub token: set GITHUB_TOKEN in .env (read-only token) or run 'gh auth login'"
GET_ONLY = "GitHub connector sends GET requests only"

TokenSource = Literal["env", "gh"]
# Shared by `hirelight doctor` and `vault connect github`.
TOKEN_SOURCE_LINES: dict[TokenSource, str] = {
    "env": "token from .env",
    "gh": "gh login (can write to your repos; a read-only GITHUB_TOKEN is safer)",
}
# Why one repo was skipped, by the HTTP status of a call it needs.
_SKIP_REASONS = {404: "not found or no access", 409: "empty repository (no commits)"}


def _gh_token() -> str | None:
    """The `gh` CLI's token, or `None` when `gh` is missing, logged out or slow."""
    try:
        result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=10)
    except OSError, subprocess.SubprocessError:
        return None
    token = result.stdout.strip()
    return token if result.returncode == 0 and token else None


def resolve_token() -> tuple[str, TokenSource] | None:
    """The token and where it came from: `.env` first, then `gh auth token`, else `None`."""
    if token := GitHubSettings.load().token:
        return token, "env"
    if token := _gh_token():
        return token, "gh"
    return None


@dataclass(frozen=True)
class RepoListing:
    """One repo of the user's, as the checklist shows it."""

    name: str
    full_name: str
    private: bool
    fork: bool
    archived: bool
    language: str | None
    pushed_at: str | None
    updated_at: str | None
    default_branch: str | None

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> Self:
        """Build from one `/user/repos` item; other fields are ignored."""
        return cls(**{f.name: item.get(f.name) for f in fields(cls)})


class Commits(NamedTuple):
    """How many commits the default branch has, and the dates of the first and last."""

    count: int
    first: str
    last: str


class _Skip(Exception):
    """One repo cannot be read; the message is the skip reason."""


def _refuse_writes(request: httpx.Request) -> None:
    """Request hook: httpx runs it before the transport, so a non-GET is never sent."""
    if request.method != "GET":
        raise ConnectorError(GET_ONLY)


def _check(response: httpx.Response) -> httpx.Response:
    """The response if it succeeded, else `_Skip` with the reason for that status."""
    if response.is_success:
        return response
    status = response.status_code
    raise _Skip(_SKIP_REASONS.get(status, f"GitHub answered HTTP {status}"))


def _languages_line(languages: dict[str, int]) -> str:
    """Shares of bytes, rounded, highest first; under 1% dropped."""
    total = sum(languages.values())
    shares = [
        f"{name} {round(100 * size / total)}%"
        for name, size in sorted(languages.items(), key=lambda item: -item[1])
        if total and size / total >= 0.01
    ]
    return ", ".join(shares) or "(none)"


def content_hash(text: str, name: str) -> str:
    """The sha256 of a repo text without its commits line (V-006, D50).

    No fact is worded from commits, so a push that only adds commits leaves this hash
    alone and the vault does not read the repo again.
    """
    # The code-written commits line comes before the README, so the first match is it.
    head, found, rest = text.partition(f"\n{name} commits: ")
    if found:
        rest = rest.partition("\n")[2]
    return hashlib.sha256(f"{head}\n{rest}".encode()).hexdigest()


def releases_line(releases: list[dict[str, Any]]) -> str:
    """The releases part of a repo text: published releases as `name (date)`, or `(none)`.

    Drafts and releases with no `published_at` are dropped. The full read and the listing skip
    (V-010) both build the line here, so the two can never disagree.
    """
    published = [r for r in releases if not r.get("draft") and r.get("published_at")]
    named = [f"{r.get('name') or r['tag_name']} ({r['published_at'][:10]})" for r in published]
    return ", ".join(named) or "(none)"


def repo_text(
    meta: dict[str, Any],
    languages: dict[str, int],
    readme: tuple[str, str] | None,
    commits: Commits,
    releases: list[dict[str, Any]],
) -> str:
    """The document text of one repo. Every line code writes starts with the repo name.

    `readme` is `(path, decoded text)` or `None`; `releases` as the API gives them.
    """
    name = meta["name"]
    lines = [
        f"Repository: {meta['full_name']}",
        f"{name} URL: {meta['html_url']}",
        f"{name} description: {meta.get('description') or '(none)'}",
        f"{name} topics: {', '.join(meta.get('topics') or []) or '(none)'}",
        f"{name} homepage: {meta.get('homepage') or '(none)'}",
        f"{name} archived: {'yes' if meta.get('archived') else 'no'}",
        f"{name} languages: {_languages_line(languages)}",
        f"{name} commits: {commits.count} on {meta['default_branch']}, "
        f"first {commits.first}, last {commits.last}",
        f"{name} releases: {releases_line(releases)}",
    ]
    if readme is None:
        return "\n".join([*lines, f"{name} README: (none)"])
    path, text = readme
    if len(text) > README_LIMIT:
        text = f"{text[:README_LIMIT]}\n[README cut at {README_LIMIT:,} characters]"
    return "\n".join([*lines, f"{name} README ({path}):", text])


class GitHubConnector(Connector):
    """Reads the user's own GitHub repos: metadata, languages, README, commits, releases."""

    name = "github"
    description = "Your GitHub repos, read-only: metadata, languages, README, commits."
    auth_type = "token"
    scopes = ("metadata:read", "contents:read")
    capabilities = frozenset({"read_repos"})

    def __init__(
        self, transport: httpx.BaseTransport | None = None, token: str | None = None
    ) -> None:
        """`transport` replays saved responses in tests and evals; a given `token` skips
        the lookup (a replay needs no real token)."""
        # The client is built on first use: the registry builds `CONNECTOR` at import,
        # which must never run `gh`.
        self._transport = transport
        self._token = token
        self._http: httpx.Client | None = None
        self._token_source: TokenSource | None = None

    @property
    def token_source(self) -> TokenSource | None:
        """Where the token came from, once the first request has looked it up."""
        return self._token_source

    def _client(self) -> httpx.Client:
        """The one HTTP client; raises `ConnectorError` when there is no token."""
        if self._http is None:
            token = self._token
            if token is None:
                found = resolve_token()
                if found is None:
                    raise ConnectorError(NO_TOKEN)
                token, self._token_source = found
            self._http = httpx.Client(
                base_url=API,
                headers={
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "Authorization": f"Bearer {token}",
                },
                timeout=20,
                event_hooks={"request": [_refuse_writes]},
                transport=self._transport,
            )
        return self._http

    def _get(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        """GET `path`; a refused token or a spent rate limit stops the whole fetch."""
        response = self._client().get(path, params=params)
        if response.status_code == 401:
            message = response.json().get("message", "") if response.content else ""
            raise ConnectorError(f"GitHub refused the token (401): {message}")
        limited = response.headers.get("X-RateLimit-Remaining") == "0"
        if response.status_code in (403, 429) and limited:
            reset = int(response.headers.get("X-RateLimit-Reset", "0"))
            at = datetime.fromtimestamp(reset, UTC).strftime("%H:%M")
            raise ConnectorError(f"GitHub rate limit reached; it resets at {at} UTC")
        return response

    def _get_or_fail(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        """`_get` for calls the whole command needs: any failure is a `ConnectorError`."""
        try:
            response = self._get(path, params)
        except httpx.HTTPError as error:
            raise ConnectorError(f"Cannot reach GitHub: {error}") from error
        if response.is_error:
            raise ConnectorError(f"GitHub answered HTTP {response.status_code} for {path}")
        return response

    def login(self) -> str:
        """The login of the token's user."""
        return self._get_or_fail("/user").json()["login"]

    def list_repos(self) -> list[RepoListing]:
        """Every repo the user owns, across all pages."""
        repos: list[RepoListing] = []
        url: str | None = "/user/repos"
        params: dict[str, Any] | None = {"affiliation": "owner", "per_page": 100}
        while url:
            response = self._get_or_fail(url, params)
            repos += [RepoListing.from_api(item) for item in response.json()]
            url, params = response.links.get("next", {}).get("url"), None
        return repos

    def fetch(self, target: str) -> FetchResult:
        """Read each repo of a comma-separated `owner/repo` list into one document.

        A repo that cannot be read becomes a `SkippedItem`; a refused token or a spent
        rate limit raises `ConnectorError`.
        """
        result = FetchResult()
        for full_name in [name.strip() for name in target.split(",") if name.strip()]:
            uri = f"https://github.com/{full_name}"
            try:
                result.documents.append(self._repo_document(full_name))
            except _Skip as skip:
                result.skipped.append(SkippedItem(uri, str(skip)))
            except httpx.HTTPError as error:
                result.skipped.append(SkippedItem(uri, f"network error: {error}"))
        # Counts only: README text is the user's and may hold contact details.
        logger.info(
            "github: %d repo(s) read, %d skipped", len(result.documents), len(result.skipped)
        )
        return result

    def _repo_document(self, full_name: str) -> SourceDocument:
        """The six GETs of one repo, turned into its document."""
        base = f"/repos/{full_name}"
        meta = _check(self._get(base)).json()
        languages = _check(self._get(f"{base}/languages")).json()
        commits = self._commits(base)
        releases = self._releases(base)
        text = repo_text(meta, languages, self._readme(base), commits, releases)
        return SourceDocument(
            connector=self.name,
            name=meta["full_name"],
            uri=meta["html_url"],
            media_type="text/markdown",
            text=text,
            metadata={
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "content_sha256": content_hash(text, meta["name"]),
                "repo": meta["full_name"],
                "default_branch": meta["default_branch"],
                "pushed_at": meta.get("pushed_at") or "",
                "updated_at": meta.get("updated_at") or "",
                "releases": releases_line(releases),
                "private": "true" if meta.get("private") else "false",
            },
        )

    def releases_of(self, full_name: str) -> str | None:
        """The releases line of one repo from a single GET, or `None` when it cannot be read.

        The listing skip (V-010) compares it with the line saved at the last read. A refused
        token or a spent rate limit raises `ConnectorError`, as for any GET.
        """
        try:
            return releases_line(self._releases(f"/repos/{full_name}"))
        except _Skip, httpx.HTTPError:
            return None

    def _releases(self, base: str) -> list[dict[str, Any]]:
        """The newest five releases, drafts included (`releases_line` drops them)."""
        return _check(self._get(f"{base}/releases", {"per_page": 5})).json()

    def _readme(self, base: str) -> tuple[str, str] | None:
        """`(path, text)` of the README, or `None` when the repo has none."""
        response = self._get(f"{base}/readme")
        if response.status_code == 404:
            return None
        body = _check(response).json()
        data = base64.b64decode(body.get("content", ""))
        return body.get("path", "README"), data.decode("utf-8", errors="replace")

    def _commits(self, base: str) -> Commits:
        """The count from the `last` page number; that page holds the first commit."""
        response = _check(self._get(f"{base}/commits", {"per_page": 1}))
        newest = response.json()
        last_page = response.links.get("last", {}).get("url")
        if last_page is None:  # one page of one: a single commit
            oldest, count = newest, len(newest)
        else:
            oldest = _check(self._get(last_page)).json()
            count = int(httpx.URL(last_page).params["page"])
        if not newest:
            raise _Skip(_SKIP_REASONS[409])
        return Commits(count, _commit_date(oldest[-1]), _commit_date(newest[0]))


def _commit_date(item: dict[str, Any]) -> str:
    return item["commit"]["committer"]["date"][:10]


CONNECTOR = GitHubConnector()
