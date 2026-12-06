# Plan V-010: Skip unchanged GitHub repos from the listing

Spec: `specs/vault/V-010-listing-skip/spec.md` (approved 7 Dec 2026). Decisions: D55.
Branch: `feat/vault-v010-listing-skip`. After approval this file is copied to
`specs/vault/V-010-listing-skip/plan.md`, with `tasks.md` next to it.

## Context

bitbyte's baseline: a repeat `vault ingest github` over 29 unchanged repos sends 178 GitHub
requests and spends 0 tokens. The checklist already knows "29 probably unchanged", but nothing acts
on that guess, and the listing is fetched twice. After V-010 the same run sends 31 requests (`/user`,
`/user/repos` and 29 `/releases`), and no change is missed: one releases GET per repo covers
releases, because the timestamps can't be trusted for them (D55).

## Agent shape

Plain Python only (CLAUDE.md section 5). No LLM decision is involved: no agent, prompt, tool or model
call changes, so no LangChain API is touched and no docs check is needed.

## Files and functions

### 1. `src/hirelight/connectors/github.py` (connector, GET only)

- `RepoListing` gains `updated_at: str | None` and `default_branch: str | None`. `from_api` already
  reads every field, so no other change is needed.
- New pure function, used both by `repo_text` and by the skip check, so the two lines can never differ:

  ```python
  def releases_line(releases: list[dict[str, Any]]) -> str:
      """The releases part of a repo text: published releases as `name (date)`, or `(none)`."""
  ```

  It also drops drafts and releases without `published_at`. That filter moves here from
  `_repo_document`, so both paths share it. `repo_text` then writes
  `f"{name} releases: {releases_line(releases)}"`.
- New private `_releases(base) -> list[dict]`: the one `GET {base}/releases?per_page=5` through
  `_check(self._get(...))`. `_repo_document` uses it.
- New public method:

  ```python
  def releases_of(self, full_name: str) -> str | None:
      """The releases line of one repo from a single GET, or `None` when it cannot be read.

      A refused token or a spent rate limit raises `ConnectorError`, as for any GET.
      """
  ```

  `_Skip` and `httpx.HTTPError` give `None`, so the caller falls back to a full read.
- `_repo_document` metadata gains `"updated_at": meta.get("updated_at") or ""` and
  `"releases": releases_line(published)`. `default_branch` is already there.

### 2. `src/hirelight/components/vault/api.py`

- `LISTING_KEYS = ("pushed_at", "updated_at", "default_branch")`, and
  `RECORDED_KEYS = (*LISTING_KEYS, "releases")`.
- New, shared with the checklist:

  ```python
  def listing_records(store: BaseStore, user_id: str, repo: RepoListing) -> list[Item]:
      """Source records of `repo` read at the listing's pushed_at, updated_at and default_branch.

      Empty when any of the three is missing from the listing.
      """
  ```

  This is one `store.search((user_id, SOURCES), filter={"uri": ..., **listing values})`. A repo has
  few records, so the limit is 20.
- `_record_source(store, user_id, document, *, key=None, ingested_at=None)` saves every
  `RECORDED_KEYS` value the document's metadata has. Today only `pushed_at` is saved, so files are
  unchanged. With `key` and `ingested_at` it updates an existing record (the hash-skip refresh) and
  keeps the date of the real read.
- `_ingested_before` returns the matching `Item | None` instead of its `ingested_at`. Its 3 callers
  (`_ingest_one`, `ingest_github`, `_sync_files`) read `.value["ingested_at"]`. The GitHub caller
  needs `item.key` for the refresh.
- New private `_skip_from_listing(github, store, user_id, names, listings) -> tuple[set[str], list[SkippedFile]]`:
  - candidates are the names whose listing has `listing_records`;
  - each candidate gets one `github.releases_of(name)`;
  - a repo is skipped when some record's `releases` equals that line, with the reason
    `unchanged since {newest ingested_at[:10]} (listing)`;
  - it returns the names still to fetch and the skipped items.
- `ingest_github(..., login: str | None = None, listings: list[RepoListing] | None = None)`:
  - it fetches `login` and `listings` only when they aren't given;
  - unless `force`, it runs `_skip_from_listing` before `github.fetch`;
  - on a hash skip it calls `_record_source(store, user_id, document, key=item.key, ingested_at=item.value["ingested_at"])`;
  - if no names are left, it doesn't call `github.fetch` at all (an empty target).
  - The docstring gets the listing skip.

### 3. `src/hirelight/components/vault/checklist.py`

- `probably_unchanged` counts ticked repos with `listing_records(...)`, and makes no GET. The
  docstring now says the guess can understate as well as overstate (a new release on a matching
  repo).

### 4. `src/hirelight/components/vault/cli.py`

- `_checklist(login, listings, store, force)` takes what the caller fetched, instead of a connector.
- `_ingest_github` fetches `login` and the sorted listings once, then passes them to `_checklist`
  and to `ingest_github`. This applies on every path (`--yes`, `--repos`, the checklist), so each
  path sends one `/user` and one `/user/repos`.
- `connect_command` already fetches both and now passes them to `_checklist`. Its duplicate fetch
  goes away too, at no extra cost.

### 5. Fixtures and recorder (no re-recording)

- `tests/fixtures/github/record.py`: `REPO_FIELDS` gains `updated_at`. The listing uses
  `asdict(RepoListing)`, so it picks up both new fields by itself.
- To keep the saved texts and `expected/Dots_and_Boxes.txt` intact, the 14 repos are not recorded
  again. Instead, a one-off scratch script makes one GET-only `/user/repos` call through the
  connector and refuses any private repo. It then adds the live `updated_at` and `default_branch`
  to `user_repos.json`, and `updated_at` to each `<repo>.json` metadata body. Only the 14 public
  repos are written.
- `tests/fixtures/github/README.md` says when and how these two fields were added.

### 6. Docs

- `docs/vault-guide.md`: the GitHub ingest phases (the listing skip before the download, the new
  skip reason, `--force`), and the checklist count. The PDF still builds.
- `prd/01-profile-vault.md` section 4: one paragraph on the listing skip (D55).

## Contracts

None changed. `SourceDocument.metadata` is a free `dict[str, str]`. Source records are vault store
values, not a contract. No schema version bump and no regeneration.

## Dependencies

None new.

## Tests (written first)

All of them use the existing fixtures (`github_replay`, `store`, `scripted`) and never import from
`conftest.py`. Changes are simulated with `github_replay` overrides: an edited `/user/repos` body or
`/releases` answer.

`tests/connectors/test_github.py`
- `test_listing_carries_updated_at_and_default_branch`
- `test_document_metadata_carries_updated_at_branch_and_releases_line`: `metadata["releases"]` equals the text's releases line
- `test_releases_line_drops_drafts_and_unpublished_and_says_none`
- `test_releases_of_sends_one_get_and_matches_the_document_line`
- `test_releases_of_is_none_on_404_500_and_network_error`
- `test_releases_of_raises_on_401_and_spent_rate_limit`

`tests/components/vault/test_github_ingest.py` (a module fixture gives the transport's `requests`)
- `test_unchanged_repos_are_skipped_from_the_listing_with_one_get_each`: only `/user`, `/user/repos` and `/releases`, every reason ends in `(listing)`, no model calls
- `test_changed_listing_value_or_releases_line_reads_that_repo_only` (parametrized over `pushed_at`, `updated_at`, `default_branch` and the releases line)
- `test_releases_get_failure_falls_back_to_a_full_read` (404, 500)
- `test_hash_skip_saves_listing_values_and_keeps_ingested_at_then_skips_from_listing`
- `test_pre_v010_record_is_read_once_then_skipped_from_listing`
- `test_force_reads_every_repo`: extends the existing rerun test
- `test_named_repo_is_skipped_from_the_listing`
- `test_given_login_and_listings_send_no_user_or_listing_get`

`tests/components/vault/test_sync.py`
- `test_sync_github_over_unchanged_repos_makes_no_model_call_and_skips_from_listing`

`tests/components/vault/test_vault_cli.py`
- `test_checklist_count_uses_listing_values_and_sends_no_releases_get`
- `test_ingest_github_yes_sends_user_and_listing_once`
- Existing tests that count requests or check the checklist are updated where the counts change.

## Verification

1. `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `pre-commit run --all-files`; show the output.
2. Build the guide PDF with the pandoc command in the guide.
3. The live check, GET only, with the `LANGSMITH_*` variables unset:
   - `cp -r ~/HireLight/data <scratch>/data`;
   - `HIRELIGHT_DATA_DIR=<scratch>/data uv run hirelight vault sync --source github`, twice;
   - then `... vault ingest github --yes`.
   - Count the GitHub requests from httpx's INFO lines (expected 31 on the last run, baseline 178) and the tokens (expected 0).
   - Write it all to `research/notes/2026-12-07_v010_live.md`.
   - If run 1 spends tokens because a repo really changed since 6 Dec, report it and don't treat it as a failure.
4. Commit series, for example `feat(vault): skip unchanged GitHub repos from the listing`, then the handoff: `research/SESSION.md` and the next prompt.

## Risks

- The hash-skip refresh writes listing values to a record whose text was read earlier. This is safe
  because the hash proves the text is identical.
- The fixture patch mixes 5 Dec bodies with 7 Dec `updated_at` values. Tests only compare listing
  values with saved ones, so this doesn't matter, and the README records it.
