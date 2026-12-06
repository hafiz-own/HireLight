# Tasks V-010: Skip unchanged GitHub repos from the listing

- [x] 1. Fixtures: add live `updated_at` and `default_branch` (one GET-only `/user/repos`, the 14 public repos only); `record.py` keeps `updated_at`; fixtures README.
- [x] 2. Connector tests, then `RepoListing` fields, `releases_line`, `_releases`, `releases_of`, document metadata.
- [x] 3. Ingest tests, then `listing_records`, `_record_source` (keys, refresh), `_ingested_before` returns the item, `_skip_from_listing`, `ingest_github(login=, listings=)`.
- [x] 4. Sync test (listing skip through `sync`).
- [x] 5. CLI tests, then `probably_unchanged` and `_checklist(login, listings, ...)` with one listing per command.
- [x] 6. Docs: `docs/vault-guide.md`, `prd/01-profile-vault.md` section 4; the guide PDF builds.
- [x] 7. Verify: `uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit run --all-files`.
- [x] 8. Live check on a scratch copy of `~/HireLight/data`; `research/notes/2026-12-07_v010_live.md`.
- [x] 9. Commit, then the handoff (`research/SESSION.md`, next prompt).
