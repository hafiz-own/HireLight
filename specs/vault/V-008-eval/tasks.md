# Tasks V-008: the vault eval

From `plan.md`. Tests first where practical.

- [x] 1. Harness: `repetitions` via `evaluate(num_repetitions=)`, `CaseScores`, `worst`, run number in failures
- [x] 2. Harness: `preflight` hook and per-case outputs saved next to the report
- [x] 3. Harness: `--all` and `summary=` in `add_eval_command`
- [x] 4. Matcher: parametrised `_assign`, `match_details`, bullet-only embedding pass (cosine >= 0.82)
- [x] 5. Gold-list tests for `abdullah_gold.json` (keys, kinds, self-match, quotes in the PDF)
- [x] 6. Vault spec: per-case gold, `_embed`, embed pairs in comments, preflight, `repetitions=3`; dataset gold names and the second-CV line
- [x] 7. `summary.py` (PRD section 7 table) and CLI wiring
- [x] 8. Offline verify (`uv run pytest`, `ruff check`, `ruff format --check`, `pre-commit`), commit
- [x] 9. Live `vault eval --all` on `cx/gpt-5.6-luna`; live note, PRD numbers, eval table to bitbyte, commit
- [x] 10. Handoff: `research/SESSION.md`
