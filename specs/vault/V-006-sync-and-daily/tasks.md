# Tasks V-006: Sync and the daily check

- [x] 1. Commit spec, plan, D50 and the PRD lines.
- [x] 2. `DailySettings` and the `[vault.daily]` toml section, with the config test.
- [x] 3. `content_hash` in the GitHub connector (`content_sha256` metadata), with its tests.
- [x] 4. `_record_source` and `_ingested_before` use `content_sha256` (then `sha256`), with the V-005 test update.
- [x] 5. `lock.py` (`VaultBusy`, `vault_lock`), wired into `ingest` and `ingest_github`, with `test_lock`.
- [x] 6. The `max_tokens` cap in `ingest_github`.
- [x] 7. `sync` (GitHub part, files part, merged report), with `test_sync`.
- [x] 8. `daily`, `last_daily`, `daily_line`, `daily_failed`, with `test_daily`.
- [x] 9. CLI: `vault sync`, `vault daily [--last]`, the summary line in `show` and `review`, busy handling; manifest; CLI tests.
- [x] 10. Verify: `uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit`.
- [x] 11. Live check (`test_sync_live.py`: passed, note written), live note, spec status, PRD and D50 outcome; commit.
- [x] 12. Handoff: `research/SESSION.md`.
