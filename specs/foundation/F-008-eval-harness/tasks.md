# Tasks F-008: Eval harness

- [x] 1. Plan copied, spec Approved, missing-score rule in the spec, this file.
- [x] 2. `src/hirelight/testing.py` + `tests/test_testing.py`; `tests/test_approvals.py` uses it.
- [x] 3. `log.configure_tracing()` + tests in `tests/test_log.py`; called from the CLI root callback.
- [x] 4. `tests/evals/` toy dataset, conftest, `test_harness.py` (red), then `src/hirelight/evals/harness.py` (green).
- [x] 5. `src/hirelight/evals/judge.py` + `tests/evals/test_judge.py`.
- [x] 6. `add_eval_command` + `tests/evals/test_eval_cli.py`.
- [x] 7. Live tests: `test_judge_live.py` (run), `test_upload_live.py` (skips without a key).
- [x] 8. `uv run pytest`, ruff check, ruff format --check, pre-commit.
- [ ] 9. Commits (docs, feat); fast-forward `main`.
