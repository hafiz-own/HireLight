# Tasks V-011: Search finds repos by name and exact words

- [x] 1. Tests, then `search_text` repo name (`_repo_name`).
- [x] 2. Tests, then `query_words`, `text_words`, `_near`, `word_matches`.
- [x] 3. Tests, then the word boost in `ProfileReader.search` and `no_close_match`.
- [x] 4. Tests, then `count_unsearchable` counts outdated search text; `unsearchable_line` wording.
- [x] 5. CLI tests, then `search_command`: "No close match", the outdated hint.
- [x] 6. Docs: guide search section, PRD line; the guide PDF builds.
- [x] 7. Verify: `uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit run --all-files`.
- [x] 8. Live: reindex and the 9 searches on a scratch copy of `~/HireLight/data`; `test_search_live.py`; `research/notes/2026-12-07_v011_live.md`.
- [ ] 9. Commit, then the handoff.
