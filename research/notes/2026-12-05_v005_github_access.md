# V-005 GitHub access: options, API checks and the interview (4-5 Dec 2026)

Research for the V-005-github interview: how HireLight should reach the user's GitHub
without any chance of the agent changing a repo, and which REST endpoints give what the
vault needs. Decision: D49.

## 1. bitbyte's constraint

bitbyte, verbatim: "I just don't want my agent to go rogue and take hazardous actions on my
github repos and all, apart from that, there is no problem at all to me, that's the base of
the rule you see in claude.md". bitbyte first suggested the `gh` login as the simplest way.

## 2. Options compared

| Option | Who blocks writes | Setup | Extra code | Extra tokens |
|---|---|---|---|---|
| A. `gh` login (`gh auth token`), code fetches | our code (GET-only, tested) | none | smallest | none |
| B. fine-grained read-only token in `.env`, code fetches | GitHub + our code | create a token once | smallest | none |
| C. GitHub App, device-flow login, code fetches | GitHub + our code | register an app once | about 60-80 lines (device flow, refresh) | none |
| D. GitHub MCP server, read-only, agent fetches | MCP read-only mode + token | Docker or Go binary + token | capture tool output as sources for the quote check; fake MCP server in tests | estimated 1K-5K per model call |

Chosen by bitbyte: **B with A as fallback** (`GITHUB_TOKEN` if set, else `gh auth token`).
In every option the agent itself gets no GitHub tool.

### The `gh` token

- `gh auth status` on bitbyte's machine (4 Dec): logged in to github.com, token `gho_...`
  (an OAuth app token) stored in the keyring.
- `gh` is a GitHub OAuth app. OAuth apps have no read-only scope for private repository
  contents (see section 3), so the token can write to every repo of the user. Hence the
  code guard (GET-only client) and the doctor warning.

### GitHub MCP server (github/github-mcp-server)

Source: https://github.com/github/github-mcp-server (README, partly read through a fetch
summary) and https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md
(read).

- Read-only, local: `--read-only` flag, or `GITHUB_READ_ONLY=1` (flag name from the README
  summary). README: "Read-only mode takes priority: write tools are skipped if `--read-only`
  is set, even if explicitly requested via `--tools`."
- Read-only, remote (`https://api.githubcopilot.com/mcp/`): remote-server.md: "Add
  `/readonly` to the end of any URL to restrict the tools in the toolset to only those that
  enable read access." Header `X-MCP-Readonly`: "Enables only "read" tools."
- Toolsets: "The GitHub MCP Server supports enabling or disabling specific groups of
  functionalities via the `--toolsets` flag." `GITHUB_TOOLSETS` env wins over the flag;
  `--tools` picks single tools. "Enabling only the toolsets that you need can help the LLM
  with tool choice and reduce the context size." Remote: `/x/repos` URL or
  `X-MCP-Toolsets` header.
- Auth: PAT (`GITHUB_PERSONAL_ACCESS_TOKEN`, "it takes precedence over OAuth") or OAuth.
- Local run: Docker image `ghcr.io/github/github-mcp-server` or `go build` then
  `github-mcp-server stdio`.
- Tool counts per toolset are not stated on the pages read (the fetch summary's "repos 20"
  is unverified). Token cost estimate (mine, not measured): 150-300 tokens per tool schema,
  so 3K-5K per model call for the repos toolset, about 1K with `--tools` limited to 3-4
  tools; at 6-8 calls per repo that is 20K-40K per repo for the full toolset.
- Turned down for V-005 (bitbyte): the real costs are the honesty rule (the quote check
  needs a saved source text; agent-fetched text would have to be captured as source
  documents), numbers better computed by code, offline tests needing a fake MCP server,
  and an extra process. Possible later spec as a teaching demo of `MCPAdapter`.

### GitHub App login (device flow)

Source: https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app (read).

- "A GitHub App user access token only has permissions that both the user and the app
  have. For example, if the app was granted permission to write the contents of a
  repository, but the user can only read the contents, then the user access token can only
  read the contents."
- "GitHub Apps do not request scopes during authorization to decide which resources the
  resulting token can access."
- Device flow: "CLI tools, simple Raspberry Pis, and desktop applications should use the
  device flow." It must be enabled in the app's settings first.
- "By default, the user access token expires after 8 hours" (`expires_in` 28800); the
  refresh token lasts 6 months (`refresh_token_expires_in` 15897600).
- Deferred: right for the deployed Orchestrator (other users log in through the web UI),
  too much setup and code for V-005.

## 3. OAuth apps versus GitHub Apps

Source: https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/differences-between-github-apps-and-oauth-apps (read).

- "In general, GitHub Apps are preferred to OAuth apps because they use fine-grained
  permissions, give more control over which repositories the app can access, and use
  short-lived tokens."
- "OAuth apps can't use granular permissions."
- "OAuth apps need to request the `repo` scope to get access to issues, pull requests, or
  anything owned by the repository."
- Scope table, OAuth column: public repositories `public_repo`; repository code/contents
  `repo`.
- Not verified: the scopes page
  (https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps)
  was refused by the fetch proxy, so the claim "no read-only private-repo scope" rests on
  the comparison page above.

## 4. REST endpoints checked live (4 Dec, `gh api`, GET only, public repo)

Run against `hafiz-own/Dots_and_Boxes` and `hafiz-own/ccna_resources`:

| Call | Result |
|---|---|
| `GET /repos/{o}/{r}` | `default_branch` `master`, `fork` false, `archived`, `created_at`, `pushed_at`, `homepage` null, `topics` [], `description` null, `visibility` public |
| `GET /repos/{o}/{r}/languages` | `{"Python": 77111}` (bytes per language) |
| `GET /repos/{o}/{r}/readme` | `name` README.md, `encoding` base64, `size` 3162; on a repo without one: 404 `Not Found` |
| `GET /repos/{o}/{r}/commits?per_page=1` | 200; `Link: ...page=2>; rel="next", ...page=13>; rel="last"`, so 13 commits; the `last` page holds the first commit |
| `GET .../commits?per_page=1&author=hafiz-own` | `rel="last"` page 10 (10 of 13 commits by the login) |
| `GET /repos/{o}/{r}/releases` | 2 releases |
| `GET /repos/{o}/{r}/stats/contributors` | **202 Accepted** (still computing): not used |
| Rate limit headers | `X-Ratelimit-Limit: 5000`, remaining 4977 (authenticated) |

Not verified live: the empty-repository response of `/commits` (documented elsewhere as
409 "Git Repository is empty"; no empty repo on the account to test), pinned repositories
(I know of no REST endpoint for them; GraphQL `pinnedItems` is the usual route), the
unauthenticated limit (commonly 60 per hour).

## 5. bitbyte's account (4 Dec, `gh repo list`)

51 repos: 18 private, 5 forks (`ytmusicapi-patched`, `gytmdl-patched`, `dotfiles`, `pomo`,
`Simple-Java-Calculator`; the first two carry the user's own patches). Variants of one
project: `Dots_and_Boxes`, `FINAL_dots_and_boxes` (private), `Dots_and_boxes_CLI`;
`psl-live-demo` and `-old`; `carouself` and `carouself_vercel`. Backups and dumps: `Code`,
`Coding`, `DSA-backup`, `neetcode-submissions-etgrd7oc`. CV projects with GitHub links:
`Dots_and_Boxes`, `space_invaders`, `story_scene`.

## 6. Interview answers (bitbyte, 4-5 Dec)

1. Access: B with A as fallback (above).
2. Agent shape: main agent plus a `repo-reader` subagent, as D42 planned.
3. Repos read: all public non-forks by default; private repos only by name.
4. Committed fixtures: public repos only.
5. Forks: all skipped.
6. Practice, backup and duplicate repos: the agent judges, with a reason; a variant adds
   evidence to its project; it asks only when it cannot tell.
7. A kept repo becomes a project entry with 1-3 bullets plus skills, and a repo matching a
   stored project adds evidence to it.
8. Contribution share: bitbyte, verbatim: "I don't think that is required in resume, it's
   just my project that is it, such things only come up if they do in interviews." Claude
   raised the team-repo overclaim risk and offered a hidden guard; bitbyte chose to ignore
   the share completely.
9. Commands: `vault connect github` and `vault ingest github`; `vault sync` stays in V-006.
10. The GitHub judge (PRD section 7) runs in V-005 on saved fixtures.
11. Eval repos: `Dots_and_Boxes`, `space_invaders`, `story_scene`, `Dots_and_boxes_CLI`,
    `Coding-Agent`, `feeder-24`, `calculator-mcp-server`, `Calculator`,
    `neetcode-submissions-etgrd7oc`, `ccna_resources`, `dotfiles`.

## 7. Spec review answers (bitbyte, 5 Dec)

1. Judge over 10 repos: add `carouself`, `Vision-Voice` and `Youtube-Video-query-solver`
   as kept fixture repos (14 fixture repos, 13 read).
2. Repo choice revised, bitbyte verbatim: "I think while ingesting, it lists all repos in
   form of checklist in cli and we check all we want, isn't this better then our previous
   agreement? and defaults to all public ones?" Claude agreed (it meets main PRD section 8
   "only repos the user allows" and puts the cost in front of the user) and added: saved
   ticks as the next defaults, forks not tickable, a cost line, `--yes` for scripts.
   Checklist style: numbered list with plain Typer prompts, no new dependency
   (`questionary` arrow-key checkboxes turned down).
3. The spec details Claude chose (D49 part B) are accepted.
