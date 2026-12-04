# Tasks V-004: Any file

- [x] 1. Contracts: `DocumentType` in contracts, `IngestReport` v4 (v3 upgrade); schemas; fixture; contract tests
- [x] 2. Foundation: `vision` role (`config.py`, `llm.py`, `.env.example`, doctor detail, CLAUDE.md section 6); tests
- [x] 3. Files connector drops NUL characters; tests
- [x] 4. `text.py`: space-blind fallback in `find_quote`; `location` for transcripts; tests
- [x] 5. `conflicts.py`: `same_cgpa`; tests
- [x] 6. `tools.py`: six types, `holder_name`, holder match, `not_users` refusals; tests
- [x] 7. `vision.py` + `api.py`: transcription, image copy, sha check, scanned and partly scanned PDFs, lazy vision model, counted tokens; tests
- [x] 8. Agent: prompt step 1, `task_message` for transcripts, `read-certificate` and `read-document` skills; agent tests; fixed-prompt ceiling re-set
- [x] 9. Eval harness `--dataset` extra specs; CLI test
- [x] 10. Fixtures and samples: rendered PNG, samples (notes, lecture notes, project doc .docx, README), planted other certificate (+ README row)
- [x] 11. `files_spec.py` + `files_dataset.jsonl`, wired in `cli.py`; offline gate tests
- [x] 12. Full offline verify: pytest, ruff check, ruff format --check, pre-commit
- [ ] 13. Manual live ingests of the 7 files; live-eval note; budgets to bitbyte (stop)
- [ ] 14. Live `vault eval --dataset files` and `vault eval`; tables to bitbyte; PRD, spec and D48 outcome
- [ ] 15. Commit series; handoff (`research/SESSION.md`)
