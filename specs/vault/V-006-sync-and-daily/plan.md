# Plan V-006: Sync and the daily check (proposals only)

Spec: `spec.md`. Plan approved by bitbyte in plan mode, 6 Dec 2026. Decisions: D50.

## Context

V-005 reads GitHub only when the user runs `vault ingest github`. V-006 keeps the vault fresh. `vault sync` finds new or changed repos and changed files the vault read before, and the optional daily check runs the same thing from the user's own scheduler under a token cap. Both only ever propose: nothing confirmed changes. Most of the machinery exists already:

- `ingest_github(repos=None)` reads the saved ticks plus new public non-forks.
- `_ingested_before` and `_record_source` skip unchanged documents.
- `_ingest_one` reads one file.
- `_report_lines` and `_finish` print a report.

V-006 adds a commits-free hash, a files pass over the recorded paths, a cap, a lock, a saved daily report and two commands.

## Agent shape

Plain Python around the existing deep-agent runs (D42, D49). No new agent, tool, skill or prompt: the GitHub and file runs are exactly V-005's and V-004's.

## Contracts

None bumped. `SourceDocument` v1 gains one metadata key on GitHub documents (`content_sha256`), as V-005 added its keys. `IngestReport` v5 carries the sync and daily reports unchanged. Schemas and fixtures stay as they are.

## Files and functions

### Foundation

- `config.py`: `DailySettings(BaseModel)` (`enabled: bool = False`, `max_tokens: int = Field(100_000, ge=1)`); `VaultSettings.daily: DailySettings = DailySettings()`.
- `hirelight.toml`: a commented `[vault.daily]` section with both keys, the cron line, and a pointer to `vault daily --help` for the systemd timer.
- `connectors/github.py` `_repo_document`: adds `"content_sha256"`, the sha256 of the text without the `<name> commits: ` line. A small module function `content_hash(text, name)` does it and is tested directly.

### Vault: `components/vault/lock.py` (new, about 30 lines)

- `class VaultBusy(RuntimeError)`.
- `@contextmanager vault_lock(data_dir: Path)`:
  - opens `data_dir/vault/run.lock` and takes `fcntl.flock(fd, LOCK_EX | LOCK_NB)`. `BlockingIOError` raises `VaultBusy("another vault run is in progress")`;
  - **re-entrant in one process** through a module-level set of held paths, because `sync` calls `ingest_github` and both take the lock (two `flock`s on separate descriptors in one process would clash on Linux);
  - closes the descriptor in `finally`; the OS releases it when a process dies.
  - `shortcut: no lock on Windows (fcntl is Unix only); add msvcrt.locking if a Windows user needs it`. On Windows the import is guarded and the lock does nothing.

### Vault: `api.py`

- `_record_source`: also stores `content_sha256` when the document has it.
- `_ingested_before`: when the document has `content_sha256`, it searches by that first, then by `sha256`. The `sha256` search covers V-005 records (D50 answer 11) and files. One rule for `ingest_github` and sync.
- `ingest`, `ingest_github`: the body runs inside `with vault_lock(data_dir):`.
- `ingest_github(..., max_tokens: int | None = None)`: before each batch, if the tokens of the documents so far (`input_tokens + output_tokens`, which already include the repo-reader's calls) reach `max_tokens`, each repo of the remaining batches becomes `SkippedFile(uri, CAP_REASON)` and is not recorded. A shared helper `_spent(report)` does the sum.
- New constants: `CAP_REASON = "daily token cap reached; next check"`, `GITHUB_TIP = 'not used: run "vault ingest github" once to choose repos'`, `GONE_REASON = "gone or moved; its facts are unchanged"`, `DAILY = "daily"`.
- `sync(source=None, *, max_tokens=None, user_id, store, data_dir, model, settings, connector, vision_model) -> IngestReport`. It is public and takes the lock:
  1. GitHub (unless `source == "files"`):
     - no saved ticks gives `SkippedFile(uri="github", reason=GITHUB_TIP)`;
     - otherwise it calls `ingest_github(None, max_tokens=...)`;
     - a `ConnectorError` gives `SkippedFile(uri="github", reason=<error line>)`.
  2. Files (unless `source == "github"`): `_sync_files(report, remaining_tokens, ...)`, private:
     - `_recorded_paths(store, user_id)` gives the latest record per `uri` from `store.search((user_id, SOURCES), limit=10_000)`, leaving out `https://github.com/` URIs. Records keep resolved absolute paths (`connectors/files.py:140`);
     - a missing path gives `GONE_REASON`;
     - for each other path, the cap check runs first, then `FilesConnector.fetch(path)` and `_ingest_one(...)`. `_ingest_one` already skips unchanged bytes with "already ingested on ...", so the files pass leaves those results out of `documents` and counts them only;
     - the agent and the vision model are built lazily with `functools.cache`, as in `ingest`, so an all-unchanged sync builds no model.
  3. Merges both parts into one `IngestReport(target="sync" | "sync:github" | "sync:files")` (documents, skipped_files, tokens summed per model), with `finished_at` set.
- `daily(*, user_id, store, data_dir, settings, model, connector, vision_model) -> IngestReport | None`:
  - `None` when `settings.vault.daily.enabled` is false; nothing is fetched, locked or saved;
  - otherwise it runs `sync(max_tokens=settings.vault.daily.max_tokens)` and saves `report.model_dump(mode="json")` under `(user_id, DAILY)`, key `"last"`.
- `last_daily(store, user_id) -> IngestReport | None` and `daily_line(report) -> str` (the summary line of spec section 4, with `; GitHub: <reason>` when the `github` skipped item is an error, not the tip).
- `daily_failed(report) -> bool`: an incomplete document, or a `github` skipped item that is not the tip. The CLI uses it for the exit code.

### Vault: `cli.py`

- `vault sync [--source github|files]`:
  - catches `VaultBusy`, `ConnectorError` and `ConfigError` with `_fail`;
  - an unknown source fails with a short line;
  - calls `sync(source)`, prints `report.skipped_files`' GitHub tip as a `Tip:` line through `_report_lines`, then calls `_finish(report)` (prints, decides suggestions in a terminal, exits 1 if incomplete);
  - with nothing read it prints `Nothing new.` first.
- `vault daily [--last]`:
  - `--last` prints `daily_line` and `_report_lines` of the saved report, or `No daily check has run yet`;
  - otherwise it calls `daily()`. `None` prints the off line and exits 0. If a report comes back, it prints the report (no suggestion prompts, it is unattended) and exits 1 when `daily_failed`;
  - the docstring shows the cron line and the systemd service and timer in a `\b` block (spec section 6).
- `ingest_command` also catches `VaultBusy`.
- `show` and `review_command` print `daily_line(last_daily(...))` first when a report is saved, through a helper `_daily_summary(store)`.

### Vault: `manifest.py`

Add `sync` and `daily` to the commands list if the manifest lists them (it does for V-005's commands).

## Changes during implementation

- The GitHub tip prints as the report's `skipped: github: not used: ...` line, not a separate `Tip:` line.
- Unchanged files are listed as `unchanged since <date>` skipped items, like unchanged repos, so the summary's skipped count covers both.
- A path recorded twice is read once (a set of recorded URIs), with no "latest record" logic: the unchanged check searches every record anyway.
- `manifest.py` is untouched: it has no command list.
- `--source` is checked by hand (`github`, `files` or nothing).
- `vault daily --help` escapes `[vault.daily]`, which Rich would otherwise eat as markup.
- The test fake model needs `response_metadata={"model_name": ...}` for the usage callback to count its tokens (cap tests).
- The live check measured 62,957 tokens for a batch of one repo (`research/notes/2026-12-06_v006_live_check.md`).

## Dependencies

None. `fcntl`, `functools` and `contextlib` are standard library; `httpx` and the store exist already.

## Tests, mapped to the acceptance checks

These use the conftest fixtures `github_replay`, `scripted` and `store`, are never imported from conftest, and make no network calls.

- `tests/test_config.py`: `daily` defaults; `max_tokens = 0` is refused; `[vault.daily]` loads from a tmp toml.
- `tests/connectors/test_github.py`:
  - every document has `content_sha256`;
  - an override of `/commits` (different `Link` last page and dates) keeps `content_sha256` and changes `sha256`;
  - an override of `/readme` changes both.
- `tests/components/vault/test_sync.py` (new). Its fixture `synced` seeds the 12 repos by running `ingest_github(repos=[12 names])` with a script of two `DONE` replies, then calls `save_ticks` with `ticked` = those 12 and `seen` = them plus `dotfiles`, so `Coding-Agent` is new. It also puts `profile.json` facts with some marked confirmed.
  - `test_new_repo_gives_one_proposed_entry_and_no_change_to_stored_facts`: the V-005 scripted `task` and `RepoReport` flow for `Coding-Agent`, then `propose_entry` with bullets and `propose_skills`. Exactly one new `project` entry, everything new is `proposed`, and the earlier facts' `model_dump()` is unchanged;
  - `test_commit_only_change_makes_no_model_call` and `test_readme_change_reads_the_repo_again`;
  - `test_v005_record_without_content_hash_is_read_once` (a record whose `content_sha256` is removed, through `store.put`);
  - `test_no_saved_ticks_skips_github_with_the_tip_and_files_still_run`;
  - `test_github_error_is_one_skipped_item_and_files_still_run` (a 401 override);
  - files: `test_changed_file_is_ingested_again`, `test_unchanged_file_makes_no_model_call`, `test_gone_file_is_reported_and_its_facts_unchanged`, and `test_latest_record_per_path_counts`. These use a tmp `.md` note ingested first, then edited or deleted;
  - `test_cap_stops_new_work_and_the_rest_is_read_next_time`. The fake model's usage metadata sets the tokens; `FakeChatModel` already reports usage, or else the test uses a scripted `AIMessage` with `usage_metadata`;
  - `test_source_github_reads_no_files` and `test_source_files_makes_no_github_call`, checked with the transport's `requests`.
- `tests/components/vault/test_daily.py` (new):
  - off: no requests, no model, no lock file created, no saved report;
  - on: the cap comes from the settings, the report is saved, suggestions are pending and questions open;
  - `daily_line`, with and without the GitHub reason;
  - `daily_failed`.
- `tests/components/vault/test_lock.py` (new):
  - a raw `fcntl.flock` held on `run.lock` from the test makes `ingest`, `ingest_github` and `sync` raise `VaultBusy` before any request or model call;
  - re-entry in one process works;
  - the lock is free after the holder raises.
- `tests/components/vault/test_vault_cli.py`:
  - `sync` with each source (`sync` patched), plus the tip line;
  - `daily` when off, and `daily --last` with and without a saved report;
  - the summary line in `show` and `review`;
  - busy prints the message and exits 1.
- `tests/components/vault/test_github_ingest.py`: the existing unchanged-skip test also checks that `content_sha256` is recorded.
- `tests/components/vault/test_sync_live.py` (`@pytest.mark.live`): the PRD check with the real pinned model (the `get_chat_model("main")` default) and replayed fixtures. It asserts one new `Coding-Agent` entry, unchanged earlier facts and no questions, and prints the tokens for the live note.

## Order (becomes `tasks.md`)

1. Commit spec, plan, D50 and the PRD lines.
2. `DailySettings` and the toml section, with their test.
3. `content_hash` in the connector, with its tests.
4. `_record_source` and `_ingested_before` changes, with the V-005 test update and the record test.
5. `lock.py`, wired into `ingest` and `ingest_github`, with `test_lock`.
6. The `max_tokens` cap in `ingest_github`.
7. `sync`, with the GitHub part and the files part, and `test_sync`.
8. `daily`, `last_daily`, `daily_line` and `daily_failed`, with `test_daily`.
9. The CLI: `sync`, `daily`, the summary line and busy handling, with the CLI tests; the manifest.
10. Verify: `uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit`.
11. The live check, `research/notes/2026-12-06_v006_live_check.md`, the spec status and PRD outcome, a D50 outcome line, and the commit.
12. Handoff: `research/SESSION.md`.

## Verification

- `uv run pytest` (all offline), `uv run ruff check .`, `uv run ruff format --check .`, `uv run pre-commit run --all-files`.
- Manual, offline: `uv run hirelight vault daily` prints the off line; `uv run hirelight vault daily --last` prints `No daily check has run yet`.
- Live, at the end: `unset LANGSMITH_*`, then `LLM_MODEL_MAIN=cx/gpt-5.6-luna uv run pytest -m live tests/components/vault/test_sync_live.py -s`. The tokens and model calls go into the live note.

## Risks

- **The checklist's "probably unchanged" count uses `pushed_at`.** A commit-only push now counts as changed in that estimate while the real skip (by `content_sha256`) still skips it. The estimate only overstates the cost. This is noted in `probably_unchanged`'s docstring, with no code change.
- **The cap can go over by one batch** (up to 8 repos, about 172K tokens at worst for a first daily run after many new repos). The spec accepts going over by one batch or file. If bitbyte wants it tighter, batches in capped runs could be cut to 1 repo; this is not planned.
- **A repo whose README changes is read again in full,** and the agent may propose a bullet near one already stored. The D46 near-duplicate guard (>= 85) refuses it with a pointer, so the agent adds evidence or asks.
