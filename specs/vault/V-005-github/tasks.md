# Tasks V-005: GitHub

- [x] 1. `uv add httpx`; `RESOURCES.md` (httpx direct)
- [x] 2. Contracts: `FileDocumentType`, `DocumentType` + `github`, `SchemaVersion5`, `IngestReport` v5 (v3 and v4 upgrade); schemas; fixture; contract tests
- [x] 3. Config and doctor: `GitHubSettings` (`.env` only, placeholder unset), `.env.example`, `check_github` (nine checks); tests
- [x] 4. Connector `connectors/github.py`: token order, GET-only hook, lazy client, `_get` errors, `login`, `list_repos` (paged), `fetch`, `repo_text`; `testing.github_replay`
- [x] 5. Fixtures: `tests/fixtures/github/record.py` (GET only, public only), record the 14 repos, `expected/Dots_and_Boxes.txt`, README line on hand-made responses
- [x] 6. Connector tests (`tests/connectors/test_github.py`)
- [x] 7. `text.py`: `repo_at`, GitHub `location`; `tools.py`: `FileDocumentType` for `classify_document`, GitHub evidence (`source_type`, `source_ref`); tests
- [x] 8. `components/vault/github.py`: ticks, `starting_ticks`, `forks`, `batches`, `combine`, `index_lines`, `TOKENS_PER_REPO` (provisional); tests
- [x] 9. Agent: `github_skills/read-github-repo/SKILL.md`, `/github-skills/` route and deny, `RepoReport`, `repo_reader()`, `build_agent(github=)`, `github_task_message`; agent tests and GitHub fixed-prompt ceilings
- [x] 10. `api.py`: `_run_agent` refactor, `ingest_github`, re-exports; `tests/components/vault/test_github_ingest.py`
- [x] 11. CLI: `checklist.py`, `vault ingest github` (`--yes`, `--repos`), `vault connect github`, manifest; CLI tests
- [x] 12. Eval: `github_spec.py`, `github_dataset.jsonl`, wired in `cli.py`; `test_github_eval_spec.py`, `test_eval_cli.py`
- [x] 13. Full offline verify: pytest, ruff check, ruff format --check, pre-commit
- [x] 14. Manual live: `vault connect github`, checklist then `q`, `ingest github --repos <the 13>` into a seeded temp folder; live-eval note; budget and `TOKENS_PER_REPO` to bitbyte (stop)
- [x] 15. Live `vault eval --dataset github`; table to bitbyte; PRD 4.1 limits, spec and D49 outcome, API-check note
- [x] 16. Commit series; handoff (`research/SESSION.md`)
