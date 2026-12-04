# Tasks V-003: Conflicts, questions and answers

- [x] 1. Contracts: `VaultQuestion` v2 + `QuestionOption` (v1 upgrade); schemas; fixture; contract tests
- [x] 2. `conflicts.py`: `same_date`, `same_entry`, `differing`, `keep_option`, `repeat_of`, `is_stale`
- [x] 3. Tools: guard in `_record` (`Conflict`), bullets under the stored entry, `option_texts` refusal, `ask_question` with kind and options, never re-ask; `test_conflicts.py`
- [x] 4. `questions.py`: `open_questions`, `answer`, `dismiss`, `add_user_fact`, `open_count`; `test_questions.py`
- [x] 5. Memory origin `questions`; `test_memory.py`
- [x] 6. Skill `conflict-check`, read-cv pointer, system prompt; agent tests; measure the ceiling
- [x] 7. `question_walk.py`, `edit_form(note=)`, public `reason_prompt` / `save_rule`; CLI `questions`, `answer`, `dismiss`, open-question lines; `api.py` re-exports; CLI tests
- [x] 8. Eval: `conflicts.md`, dataset case 4, snapshot/questions in `target`, CV-only `questions_ok`, four new gates, `.md` budget; `test_eval_spec.py`
- [x] 9. Verify: pytest, ruff, pre-commit
- [x] 10. Live: vault eval (one run; `conflicts_found` 3/4, accepted as a known gap) + manual checks (no `--force` rerun); research note; docs (spec, PRD ceiling, D47 outcome); commits
- [x] 11. Handoff: `research/SESSION.md`
