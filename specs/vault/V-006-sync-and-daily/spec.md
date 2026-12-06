# Spec V-006: Sync and the daily check (proposals only)

| | |
|---|---|
| Status | Done (6 Dec 2026): every offline acceptance check passes (743 tests, ruff, pre-commit). Live check on `cx/gpt-5.6-luna` passed: the new `Coding-Agent` repo gave one proposed project entry with 4 bullets, earlier facts kept status, text and details, 0 questions, 62,957 tokens in 11 model calls (`research/notes/2026-12-06_v006_live_check.md`). bitbyte kept the 100,000 daily cap and evidence growth on confirmed facts. Approved by bitbyte 6 Dec 2026 |
| Component | vault (`prd/01-profile-vault.md`) |
| Spec ID | V-006 |
| PRD refs | Vault PRD sections 2.5 (keep fresh), 3 (`vault sync`), 4 (daily check), 4.1 (unattended suggestions wait for `vault review`), 5 (PV-3, PV-7), 6 (`V-006-sync-and-daily`) |
| Contracts touched | None. `IngestReport` v5, `SourceDocument` v1 (one new metadata key, `content_sha256`, on GitHub documents), `Fact` v2, `VaultQuestion` v2 unchanged |
| Foundation touched | `config.py`: `DailySettings` under `VaultSettings` (`[vault.daily]`); `hirelight.toml` gains the commented section; `connectors/github.py`: `content_sha256` in repo metadata |
| Decisions | D50 (this interview; part B lists the details Claude chose); D49 (checklist, saved ticks, sha256 skip), D45 (same text adds evidence), D47 (a clash becomes a question) |

## Goal

The user runs `vault sync` whenever they like, or turns on the daily check and lets their own scheduler run `vault daily` once a day. Both find new or changed GitHub repos and changed files the vault read before, and turn them into proposals and questions waiting in `vault review` and `vault questions`. No stored fact's status, text or details ever changes; only its evidence may grow, as on every ingest (D45). A push that only adds commits costs no tokens.

## User stories

- As the user, I want `vault sync` to read my new public repo and propose it as a project, waiting for my review.
- As the user, I want a push that only adds commits to cost nothing, because no fact is worded from commits.
- As the user, I want `vault sync` to notice that I changed my CV file and ingest it again, so new lines become proposals and changed lines become questions.
- As the user, I want to switch on `[vault.daily] enabled = true`, add one timer line, and see "Daily check 7 Dec: ..." the next time I open `vault review`.
- As the user, I want the daily check to stop spending once it reaches its token cap and finish the rest the next day.
- As the user, I want a daily check that starts while I am ingesting to step aside, not clash with my run.

## Behaviour

### 1. Settings (`config.py`, `hirelight.toml`)

```python
class DailySettings(BaseModel):
    """The optional daily check (V-006, D50)."""

    enabled: bool = False
    max_tokens: int = Field(default=100_000, ge=1)


class VaultSettings(BaseModel):
    max_model_calls: int = Field(default=40, ge=1)
    max_tool_calls: int = Field(default=150, ge=1)
    daily: DailySettings = DailySettings()
```

`hirelight.toml` gets a commented `[vault.daily]` section with both keys and the scheduler lines of section 6.

### 2. What changed: the reread rule

- **GitHub.** The connector adds `content_sha256` to each repo document's metadata: the sha256 of the repo text with its `<repo> commits: ...` line removed. `_record_source` stores it next to `sha256`. A repo is unchanged when a complete earlier run recorded the same `content_sha256`. A record from V-005 has no `content_sha256`: the repo is unchanged only if its full `sha256` matches, so it is read again once and then follows the new rule (D50 answer 11). The rule applies to `vault ingest github` too, so there is one rule; `--force` still rereads.
- **Files.** Unchanged as today: a file is unchanged when its bytes' `sha256` matches a complete earlier run.

### 3. `sync(source=None)` (`api.py`) and `vault sync [--source github|files]`

`sync(source: Literal["github", "files"] | None = None, *, max_tokens: int | None = None, ...) -> IngestReport`. `None` means both. GitHub runs first, then files. It returns one `IngestReport` with `target="sync"` (or `"sync:github"`, `"sync:files"`): the documents, skipped items and tokens of both parts.

1. **GitHub part.**
   - With no saved ticks (the user never confirmed a checklist), GitHub is not read. The report gets the skipped item `uri="github"`, reason `not used: run "vault ingest github" once to choose repos`. The CLI prints it as a tip.
   - Otherwise it calls `ingest_github(repos=None)`: the saved ticks plus public non-forks new since the save (the V-005 rule, D50 answer 2), with no checklist. Unchanged repos (section 2) are skipped before any model call.
   - A `ConnectorError` (no token, refused token, rate limit) becomes the skipped item `uri="github"` with the error line. The files part still runs.
2. **Files part.**
   - The paths come from the store's `(user_id, "sources")` records whose `uri` is not a GitHub URL. A path recorded more than once is read once.
   - A path that no longer exists gets the skipped item `gone or moved; its facts are unchanged`. No fact changes.
   - Every other path is fetched through the files connector and passed through today's `_ingest_one`, which skips unchanged bytes. A changed file is ingested again in full: same text adds evidence (D45), and a clash becomes a question (D47).
   - New files in a folder ingested before are not found (D50 answer 5).
3. **The cap.** With `max_tokens` set, the tokens spent so far (from `track_usage`) are checked before each batch and each file. Once they reach the cap, nothing new starts. Each repo or file left waits as the skipped item `daily token cap reached; next check`, and it is not recorded, so the next check reads it. One run can go over the cap by one batch or file. `vault sync` passes no cap; the daily check passes `max_tokens` from the settings.
4. **Nothing to do** (all unchanged): no model call, and the report says so.
5. **Interactive `vault sync`** prints the report and decides memory suggestions as `vault ingest` does today. It exits 1 if any run is incomplete.

### 4. `daily()` (`api.py`) and `vault daily`

- **Off** (`enabled = false`): it prints `Daily check is off: set [vault.daily] enabled = true in hirelight.toml` and exits 0. It does not fetch, lock or save anything.
- **On:** it runs `sync(max_tokens=settings.vault.daily.max_tokens)` and saves the report in the store under `(user_id, "daily")`, key `"last"`, as `IngestReport` JSON.
  - It is never interactive: memory suggestions stay pending for `vault review` (PRD 4.1), and questions stay open.
  - Exit code: 1 when a run is incomplete or the GitHub part failed with an error, so the scheduler logs it; 0 otherwise. Nothing is retried in the same run (D50 answer 9).
- **`vault daily --last`** prints the saved report in the same layout as `vault ingest`, or `No daily check has run yet`.
- **Summary line.** `vault review` and `vault show` print one line first when a daily report is saved:

  ```text
  Daily check 2026-12-07: 1 document read, 3 facts proposed, 0 questions, 11 skipped, 0 incomplete (24,310 tokens)
  ```

  A failed GitHub part adds `; GitHub: <reason>`.

### 5. One vault run at a time (`api.py`)

- `ingest`, `ingest_github` and `sync` hold an exclusive, non-blocking `fcntl.flock` on `data/vault/run.lock` for the whole call. `daily` takes it through `sync`.
- A second run gets `VaultBusy("another vault run is in progress")`. The CLI prints the message and exits 1, before any fetch or model call.
- The OS releases the lock when a process dies, so a crash leaves no stale lock. The file itself stays and holds nothing.
- `fcntl` is Unix only: `shortcut: no lock on Windows; add msvcrt.locking if a Windows user needs it`.

### 6. Scheduling (documentation only, no code)

`vault daily --help` and the `[vault.daily]` comment in `hirelight.toml` show both ways to schedule it. HireLight writes no timer itself (D50 answer 1).

```text
# cron (crontab -e): every day at 09:00
0 9 * * * cd /path/to/hirelight && uv run hirelight vault daily >> data/daily.log 2>&1

# systemd user timer: ~/.config/systemd/user/hirelight-daily.service
[Service]
Type=oneshot
WorkingDirectory=/path/to/hirelight
ExecStart=/usr/bin/env uv run hirelight vault daily

# ~/.config/systemd/user/hirelight-daily.timer
[Timer]
OnCalendar=daily
Persistent=true
[Install]
WantedBy=timers.target

# then: systemctl --user enable --now hirelight-daily.timer
```

`Persistent=true` makes a laptop that was off at the time run the check when it next wakes.

## Edge cases and errors

- **Daily is on but the model server is down:** the batches and files are `incomplete`, the report is saved, the summary line shows the count, and the exit code is 1. Nothing is recorded, so the next check reads them again.
- **GitHub rate limit or a missing token in a daily run:** the GitHub part is one skipped item with the reason, and files still run.
- **A repo unticked since it was last read:** it is not read. Its facts are unchanged.
- **A repo deleted or turned into a fork:** it is dropped from the ticks (V-005). Its facts are unchanged.
- **A file that changed back to bytes read before:** it is unchanged (its `sha256` is recorded) and skipped.
- **A file recorded by a relative path:** today's records keep the resolved absolute path, so nothing extra is needed.
- **Two vault runs at once:** the second exits with `another vault run is in progress` (section 5).
- **A cap smaller than one batch:** the first batch still runs (the check happens before work starts), then everything else waits.
- **A `ConfigError` inside a daily run** (for example no `main` model configured): the command exits 1 with the message and no report is saved. This is a known limit: the scheduler's log shows it.
- **The saved daily report is from an older `IngestReport` version:** it loads through the contract's usual upgrade path, as stored reports do.

## Out of scope

- A timer installer, a `--watch` loop, APScheduler (D50).
- Finding new files in a folder ingested before (D50 answer 5).
- A cap on manual `vault sync`, cost estimates before a run, and retries in the same run (D50).
- Notifications (desktop, Telegram); the Orchestrator shows the tip and the summary later.
- Sources other than GitHub and files (Drive, LinkedIn export: later specs).
- Reading only the changed part of a file or README: a changed document is read in full, and the existing evidence and conflict code handles what is already stored.

## Judgment criteria

- **No unconfirmed fact leaks, no silent change:** after any sync or daily run, every fact confirmed before it is unchanged (status, text, details). It is checked in the acceptance tests.
- **Cost:** a commit-only change and an unchanged file make zero model calls (test). A daily run stops starting new work at its cap (test).
- **Question quality and honesty:** unchanged. A sync uses the same agent path as V-001 to V-005, so their evals still apply.

## Acceptance checks

- [ ] `uv run pytest tests/test_config.py`: `[vault.daily]` loads with defaults `enabled = false` and `max_tokens = 100000`; a value below 1 is refused.
- [ ] `uv run pytest tests/connectors/test_github.py`:
  - each repo document has `content_sha256`;
  - it is the same when only the commits response (count and dates) differs, and different when the README differs.
- [ ] `uv run pytest tests/components/vault/test_sync.py` (new; MockTransport over `tests/fixtures/github/`, a scripted fake chat model, `tmp_path` data folder, no network). The setup is the 14 V-005 repos, with 12 recorded as read and ticked, the CV facts seeded, and some of them confirmed.
  - **The PRD check:** `Coding-Agent` is listed but not recorded (new since the save). `sync()` reads only it, and the result is exactly one new proposed project entry, with its bullets and skills all `proposed`. Every fact that existed before keeps its status, text and details. No fact is confirmed.
  - **Commit-only change:** a recorded repo whose commits response changed makes no model call (the fake model's script is untouched) and is skipped as unchanged. A README change to the same repo makes it read again.
  - **V-005 record:** a record with no `content_sha256` and a different full `sha256` is read once. After that, a commit-only change skips it.
  - **No saved ticks:** GitHub is not read, and the report has the `run "vault ingest github" once` skipped item. Files still run.
  - **GitHub error:** a 401 makes the GitHub part one skipped item with the reason, and files still run.
  - **Files:** a recorded file whose bytes changed is ingested again. An unchanged one makes no model call. A deleted one gives the `gone or moved` skipped item, and its facts are unchanged. A path recorded twice is read once.
  - **Cap:** with `max_tokens` below one batch's tokens, the first batch runs, and every later repo and file is `daily token cap reached` and not recorded. The next `sync()` reads them.
  - `source="github"` reads no files; `source="files"` makes no GitHub call.
- [ ] `uv run pytest tests/components/vault/test_daily.py` (new):
  - off by default: `daily()` makes no GitHub call, no model call, takes no lock and saves no report;
  - on: it runs the sync with the settings' cap, saves the report under `(user_id, "daily")`, and leaves memory suggestions pending and questions open;
  - the summary line reads the saved report, including the `GitHub: <reason>` part;
  - an incomplete run makes the CLI exit 1.
- [ ] `uv run pytest tests/components/vault/test_lock.py` (new): while one process holds the lock, `ingest`, `ingest_github` and `sync` raise `VaultBusy` before any fetch or model call. The lock is free again after the holder exits, including after it raises.
- [ ] `uv run pytest tests/components/vault/test_vault_cli.py`:
  - `vault sync` and `vault sync --source github|files` call `sync` with that source and print the report and the GitHub tip;
  - `vault daily` with daily off prints the off line and exits 0;
  - `vault daily --last` prints the saved report or `No daily check has run yet`;
  - `vault review` and `vault show` print the summary line first when a daily report is saved;
  - a busy lock prints `another vault run is in progress` and exits 1.
- [ ] Existing tests pass unchanged, except where the V-005 unchanged-skip tests now also check `content_sha256`.
- [ ] Live, once at the end (`@pytest.mark.live`, `tests/components/vault/test_sync_live.py`; `LLM_MODEL_MAIN=cx/gpt-5.6-luna uv run pytest -m live tests/components/vault/test_sync_live.py`): the same setup as the PRD check above, with the real pinned model and replayed fixtures. It passes when `Coding-Agent` gives exactly one new proposed project entry, no fact that existed before changes, and there are no questions. Tokens and model calls are recorded in `research/notes/2026-12-06_v006_live_check.md`; a batch of one repo measured 62,957 tokens (6 Dec 2026).
- [ ] `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run pre-commit run --all-files` pass.

## Open questions

None from the interview. The D50 part B details (`fcntl.flock`, `content_sha256` also used by `vault ingest github`, GitHub before files, report shape, store key) are proposed here for approval.
