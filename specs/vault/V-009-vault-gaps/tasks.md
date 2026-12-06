# Tasks V-009: vault gaps

- [x] 1. Config and keys: `_ConfigPath` (`HIRELIGHT_CONFIG` from `.env`) and `LLMSettings.load`, used by `get_chat_model` and `pinned_model`; tests.
- [x] 2. Harness `--case` (refused with `--all`); tests.
- [x] 3. Same-organisation pointer in `_record` (`conflicts.same_org` public, `pointers` set); tests.
- [x] 4. `backup.py`: `export_profile`, `import_profile`, `ImportCounts`; `filing._conflict(said=)`; tests.
- [x] 5. CLI: `vault export`, `vault import`, `vault connect github [--yes]`; tests.
- [x] 6. Docs: PRD, guide (PDF build check), `.env.example`.
- [x] 7. Offline verify (`pytest`, `ruff check`, `ruff format --check`, `pre-commit`); commit.
- [x] 8. Live: `vault eval --case "tex then conflicts"` (3 runs) and one smoke ingest of the `.tex`; live note; commit.
- [ ] 9. Handoff: `research/SESSION.md`.
