# Tasks V-007: The reader, search by meaning, and proposals from other components

- [x] 1. Commit spec, plan, tasks, D51, the research note and the RESOURCES row.
- [x] 2. Test setup: move `KeywordEmbeddings`, `profile`, `profile_path` to `tests/conftest.py` (WORDS + "api", "database"); autouse fake for `get_embeddings`.
- [x] 3. `EmbeddingSettings` in `config.py`, `LLMSettings` subclasses it; config test.
- [x] 4. `NomicEmbeddings` and `get_embeddings(EmbeddingSettings)` in `llm.py`; llm tests.
- [x] 5. `FactHit` contract, `CONTRACTS`, schema, fixture.
- [x] 6. Storage writes: `search_text`, `put_fact` (embedded flag, fallback, bullet re-put), `save_profile` order, `_fact` strip; tests.
- [x] 7. `count_unsearchable`, `reindex_facts`; tests.
- [x] 8. `ProfileReader.search` (kinds, prefix, boost, min_score, limit, errors) returning `FactHit`; acceptance-query tests; F-004 test updates.
- [x] 9. Rerank (`RerankOrder`, `_rerank`, `model=`); tests.
- [x] 10. `facts_for_skill`, `skills_match`; tests.
- [x] 11. `vault/store.py` `open_vault_store`; `api.py` store sites, `reader()`, `reindex()`; `test_reader.py`.
- [x] 12. `vault_lock(wait=)`; lock tests.
- [x] 13. `filing.py` `file_proposal`, `tools.same_fact` rename; `test_file_proposal.py`.
- [x] 14. CLI: `vault search`, `vault reindex`, not-searchable line in `review` and `show`; CLI tests.
- [x] 15. `doctor` search-index check; doctor tests.
- [x] 16. Verify: `uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit`.
- [x] 17. Live check (`tests/storage/test_search_live.py`), live note, spec status, PRD and D51 outcome; commit.
- [ ] 18. Handoff: `research/SESSION.md`.
