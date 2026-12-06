# Tasks V-001: CV ingest

- [x] 0. Plan copied, spec Approved (edits A-E folded in), this file.
- [x] 1. `uv add rapidfuzz`; `IngestReport` contract, schema, fixture; contract tests.
- [x] 2. `put_contact` / `get_contact`; `VaultSettings` and `[vault]`; tests.
- [x] 3. `text.py` + `test_text.py`.
- [x] 4. `tools.py` + `test_tools.py`.
- [x] 5. `skills/read-cv`, `agent.py` + `test_agent.py`.
- [x] 6. `api.py` + `test_api.py`.
- [x] 7. `manifest.py`, `cli.py` + `test_vault_cli.py`.
- [x] 8. `cv_gold.json`, `matcher.py` + `test_eval_matcher.py`; `dataset.jsonl`, `spec.py`.
- [x] 9. pytest, ruff check, ruff format --check, pre-commit.
- [x] 10. Live `hirelight vault eval` on the pinned model: run 5 passes all thresholds and gates (runs 1-4 in notes/2026-12-04_v001_live_eval); manual ingest + show.
- [x] 11. PRD 4.1 tool list, D43 addendum; commits; fast-forward `main`.
