# Tasks V-002: Review flow, preferences and memory

- [x] 1. PRD edits (prd/01 4.1 and 6, PRD.md 7.1); spec status Approved
- [x] 2. Contracts: `Fact` v2 (+ v1 upgrade), `MemorySuggestion` v1, `IngestReport` v3; schemas; fixtures; contract tests
- [x] 3. `text.py`: `same_text`, `similarity`, `SIMILAR`; matcher and tools use them
- [x] 4. Reader: hide orphan bullets, filter `proven_by`; storage tests
- [x] 5. `review.py`: confirm, edit, reject (no silent loss), bullet_matches, move, merge, orphans; `test_review.py`
- [x] 6. `memory.py`: rules and suggestions; `suggest_memory` tool; `test_memory.py`
- [x] 7. Agent: `/memories/` route, permissions, `MemoryMiddleware` template, store param; agent tests; measure ceiling
- [x] 8. `prefs.py`: preferences and contact
- [x] 9. `api.py` re-exports; `approvals.edit_text` rename
- [x] 10. CLI: review walk, script commands, memory commands, prefs, contact, ingest suggestions, show; CLI tests
- [x] 11. Verify: pytest, ruff, pre-commit
- [x] 12. Live: vault eval + manual checks; research note; commits
