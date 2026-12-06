# Spec V-010: Skip unchanged GitHub repos from the listing

| | |
|---|---|
| Status | Approved (7 Dec 2026) |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-010 |
| PRD refs | Vault PRD section 4 (GitHub ingest, re-reading changed repos), section 3 (`vault ingest github`, `vault sync`, `vault daily`) |
| Contracts touched | None (`SourceDocument.metadata` is a free `dict[str, str]`; the source record is a vault store value, not a contract) |
| Foundation touched | `connectors/github.py` (`RepoListing`, the repo document's metadata, one new releases read) |
| Component API touched | `ingest_github` gains optional `login` and `listings` (section 7) |
| Decisions | D55 (this interview, `research/notes/2026-12-07_v010_release_timestamps.md`); D49 (GET-only connector, checklist), D50 (`content_sha256`, sync and daily) |

## Goal

A repeat `vault ingest github`, `vault sync` or `vault daily` no longer downloads every ticked repo in
full. A repo that has not changed since its last read costs one GET instead of six, and no change is
ever missed. bitbyte's baseline (7 Dec, 29 ticked repos, nothing changed): 178 GitHub requests and
0 tokens; after V-010 the same `vault ingest github` makes 31 (`/user`, `/user/repos`, 29 releases).

## User stories

- As the user, I want a daily sync over my 30 repos to finish in a few seconds when nothing changed,
  instead of making about 180 GitHub requests.
- As the user, I want a new release, a new description or a new push to be picked up on the next run,
  whatever GitHub does with its timestamps.

## Behaviour

### 1. What the listing carries

`RepoListing` gains `updated_at` and `default_branch`, read from the `/user/repos` items the listing
already fetches (no new GET). Each value covers a different kind of change:

| value | covers |
|---|---|
| `pushed_at` | README, commits, languages (anything pushed) |
| `updated_at` | description, topics, homepage, archived (changed with no push) |
| `default_branch` | the README of another existing branch, with no push (whether this moves `updated_at` is unverified) |
| releases line | a release published on an existing tag (whether this moves either timestamp is unverified, D55) |

### 2. What a read records

The repo document's metadata gains `updated_at`, `default_branch` (already there) and `releases`:
the exact releases line `repo_text` writes, after `"<name> releases: "`, for example
`v2 (2026-11-04), v1 (2026-11-04)` or `(none)`. The source record saved after a complete agent run
keeps all four next to `pushed_at`.

One function builds the releases line, from one releases read (`per_page=5`, published releases
only). The full read and the skip check both use it, so the two can never disagree.

### 3. The listing skip

In `ingest_github`, unless `force`, after the listing and the ticks and before `github.fetch`:

1. A ticked repo is a **candidate** when a source record of the user has its `uri` and the same
   `pushed_at`, `updated_at` and `default_branch` as the listing (one record matches all of them).
2. For each candidate, the connector makes one `GET /repos/{full_name}/releases?per_page=5` through
   its GET-only client and builds the releases line.
3. If that line equals the matching record's `releases`, the repo is **skipped from the listing**.
   It is not downloaded and is reported in `skipped_files` as
   `unchanged since <date> (listing)`, where `<date>` is the record's `ingested_at` (`YYYY-MM-DD`).
4. Every other ticked repo is downloaded as today. The hash check (`_ingested_before`) still decides
   whether the model reads it.

`sync` and `daily` go through `ingest_github`, so they get the skip too. A repo named on the command
line (`vault ingest github owner/repo`) gets the skip like a ticked one. A repo missing from the
listing (not owned by the user) has no listing values and is downloaded.

### 4. A hash skip saves the new values

When a downloaded repo is skipped by the hash check (for example a push that only added commits), its
current `pushed_at`, `updated_at`, `default_branch` and `releases` are saved to its source record, so
the next run skips it from the listing. `ingested_at` keeps the date of the last real read. The
report line stays `unchanged since <date>`.

### 5. The checklist count

`checklist.probably_unchanged` uses the rule from step 3.1 (`uri`, `pushed_at`, `updated_at`,
`default_branch`) and makes no GET, because the checklist promises to fetch no repo contents. It stays
a guess. It can now understate the cost as well as overstate it: a new release on a repo that matches
is found during the ingest and read there. The docstring says so.

### 6. `--force`

`--force` reads everything, as today: no listing skip, no hash skip.

### 7. The listing is fetched once per command

Today `vault ingest github` sends `/user` and `/user/repos` twice: once for the checklist (`cli.py`)
and again inside `ingest_github` (`api.py`). `ingest_github` gains optional `login` and `listings`
arguments; the CLI passes the ones the checklist already fetched. `sync`, `daily` and other callers
pass nothing and `ingest_github` fetches them as today (D55, bitbyte, added after the baseline log).

## Edge cases and errors

- **Repos read before V-010** have no saved `updated_at` or `releases`, so they are no candidates. The
  first run downloads them once. A repo whose text is unchanged is then hash-skipped at no token cost,
  and step 4 saves its values.
- **The releases GET fails** (404, 409, 5xx, network error): the repo is downloaded in full, as
  today, and the existing per-repo handling decides. A refused token (401) or a spent rate limit
  still raises `ConnectorError` and stops the run, as for any other GET.
- **`updated_at` moved for a reason that does not change the text** (a star or a settings change, as
  seen on Dots_and_Boxes, D55): the repo is downloaded and hash-skipped, and step 4 saves the new
  value. This costs GETs only.
- **A change to how `repo_text` renders** (a future code change) no longer forces a re-read once the
  listing matches. `--force` covers that.
- **Several records for one repo** (record ids are random, so a repo read twice has two): matching any
  record is safe because the listing timestamps only move forward.
- **A daily token cap** (`max_tokens`) still applies only to batches that reach the model. Skipped
  repos spend nothing.
- **An incomplete batch** records nothing, as today, so its repos are downloaded again next run.

## Out of scope

- Conditional requests (`ETag`, `If-None-Match`): a 304 does not count against the rate limit, but it
  needs a stored ETag per endpoint per repo. Not needed once one GET per unchanged repo is the cost.
- A test release on a real repo to settle the timestamp question (D55, turned down).
- Skipping files (the files connector already skips by bytes).
- Changing the checklist's lines or flips.

## Judgment criteria

Vault PRD section 7, "GitHub summaries" and "Tokens", must not get worse: this spec changes which
repos are downloaded, not how a downloaded repo is read. Measured by the offline tests below (the
same repo text, the same agent path) and the live check (0 tokens on an unchanged run). No eval rerun
is needed because no prompt, tool or model call changes.

## Acceptance checks

- [ ] `uv run pytest tests/connectors/test_github.py`:
  - `RepoListing` carries `updated_at` and `default_branch` from the listing;
  - the document's metadata carries `updated_at`, `default_branch` and `releases`, and the releases line equals the one inside its text;
  - the releases read sends one GET, through the GET-only client (a non-GET is refused), drops drafts and unpublished releases, and raises `ConnectorError` on 401 and on a spent rate limit.
- [ ] `uv run pytest tests/components/vault/test_github_ingest.py`, with a replayed transport that records every request path:
  - a second ingest of unchanged repos sends `/user`, `/user/repos` and one `/releases` per ticked repo, and nothing else;
  - given `login` and `listings`, `ingest_github` sends no `/user` and no `/user/repos`;
  - every repo is reported `unchanged since <date> (listing)`, and no model is built;
  - a changed `pushed_at`, `updated_at`, `default_branch` or releases line each leads to a full download of that repo only;
  - a releases GET that answers 404 or 500 leads to a full download;
  - a hash skip saves the new `pushed_at`, `updated_at`, `default_branch` and `releases`, keeps `ingested_at`, and the next ingest skips the repo from the listing;
  - a record without `updated_at` (pre-V-010) leads to one download, then a listing skip on the run after;
  - `force=True` downloads every repo;
  - a repo named on the command line is skipped from the listing like a ticked one.
- [ ] `uv run pytest tests/components/vault/test_sync.py`: `sync(source="github")` over unchanged repos makes no model call and reports every repo `(listing)`.
- [ ] `uv run pytest tests/components/vault/test_vault_cli.py`:
  - the checklist's "probably unchanged" count uses `pushed_at`, `updated_at` and `default_branch`, and opening it sends no `/releases` GET;
  - `vault ingest github --yes` over unchanged repos sends `/user` and `/user/repos` once each.
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `pre-commit run --all-files`.
- [ ] `docs/vault-guide.md` (the GitHub ingest phases and the skip reasons) and `prd/01-profile-vault.md` section 4 describe the listing skip. The guide PDF still builds with the pandoc command in the guide.
- [ ] Live, at the end of the spec (GET only to GitHub, no model call expected): copy `~/HireLight/data/` (it holds the 29 GitHub source records and the saved ticks) into a scratch folder, then run `HIRELIGHT_DATA_DIR=<scratch> uv run hirelight vault sync --source github` twice, with the `LANGSMITH_*` variables unset.
  - Run 1 downloads the repos read before V-010 once. They are hash-skipped with 0 tokens unless a repo really changed since 6 Dec; any tokens spent are written in the live note.
  - Run 2 reports every ticked repo `unchanged since <date> (listing)` and spends 0 tokens.
  - Then one `HIRELIGHT_DATA_DIR=<scratch> uv run hirelight vault ingest github --yes` makes 31 GitHub requests (baseline 178) and spends 0 tokens. The GitHub request count (`/user`, `/user/repos` pages, one `/releases` per ticked repo), taken from httpx's log lines, is written in `research/notes/2026-12-07_v010_live.md`. Neither real store is written.

## Open questions

None. The default-branch comparison, the migration and `--force` (D55 part B) are Claude's proposals
and are approved with this spec.
